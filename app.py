# -*- coding: utf-8 -*-
from flask import Flask, request, jsonify
import mysql.connector
from datetime import datetime
import os

app = Flask(__name__, static_url_path='', static_folder='.')

# Configuración de conexión a la base de datos
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'user': os.getenv('DB_USER', 'root'),
    'password': os.getenv('DB_PASS', 'mireinamariana'),  # ← CAMBIA TU CONTRASEÑA AQUÍ
    'database': os.getenv('DB_NAME', 'filesystem_db'),
    'auth_plugin': os.getenv('DB_AUTH_PLUGIN', 'mysql_native_password')
}

# -------------------- Utilidades de conexión --------------------
def get_conn():
    """Obtiene una conexión a la base de datos"""
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except mysql.connector.Error as err:
        print(f"❌ Error de conexión a MySQL: {err}")
        raise

def q(conn, sql, params=(), dictcur=False):
    """Ejecuta una consulta SQL"""
    cur = conn.cursor(dictionary=dictcur)
    cur.execute(sql, params)
    return cur

# -------------------- Máscaras de permisos --------------------
P_READ = 1      # Leer
P_WRITE = 2     # Escribir / modificar nombre / crear
P_EXEC = 4      # Ejecutar / entrar en carpeta
P_DELETE = 8    # Eliminar
P_LIST = 16     # Listar carpetas

# -------------------- Manejo de usuarios --------------------
def get_or_create_user(conn, username):
    """Obtiene o crea un usuario"""
    c = q(conn, "SELECT id FROM `users` WHERE username=%s", (username,), True)
    r = c.fetchone()
    if r:
        return r['id']
    c = q(conn, "INSERT INTO `users` (username, display_name) VALUES (%s,%s)", 
          (username, username))
    conn.commit()
    return c.lastrowid

def get_user_groups(conn, user_id):
    """Obtiene los grupos de un usuario"""
    c = q(conn, "SELECT group_id FROM `user_groups` WHERE user_id=%s", (user_id,))
    return [gid for (gid,) in c.fetchall()]

def get_username_by_id(conn, uid):
    """Obtiene el nombre de usuario por ID"""
    c = q(conn, "SELECT username FROM `users` WHERE id=%s", (uid,))
    r = c.fetchone()
    return r[0] if r else None

def get_current_user_id(conn):
    """Obtiene el ID del usuario actual desde el header X-User"""
    username = request.headers.get('X-User', 'root')
    return get_or_create_user(conn, username)

# -------------------- Árbol de directorios --------------------
def get_parent_id(conn, node_id):
    """Obtiene el ID del padre de un nodo"""
    c = q(conn, "SELECT parent_id FROM `nodes` WHERE id=%s", (node_id,))
    r = c.fetchone()
    return r[0] if r else None

def get_ancestors(conn, node_id):
    """Obtiene todos los ancestros de un nodo"""
    chain = []
    current = node_id
    visited = set()
    
    while current and current not in visited:
        visited.add(current)
        pid = get_parent_id(conn, current)
        if pid is None:
            break
        chain.append(pid)
        current = pid
    
    return chain

# -------------------- ACL: lectura y evaluación --------------------
def fetch_local_acls(conn, node_id):
    """Obtiene las ACL locales de un nodo"""
    c = q(conn, """
        SELECT a.*, u.username AS u_name, g.name AS g_name
        FROM `acl_entries` a
        LEFT JOIN `users` u ON (a.principal_type='USER' AND a.principal_id=u.id)
        LEFT JOIN `groups` g ON (a.principal_type='GROUP' AND a.principal_id=g.id)
        WHERE a.node_id=%s
        ORDER BY a.priority DESC, a.id ASC
    """, (node_id,), True)
    return c.fetchall()

def fetch_inherited_acls(conn, node_id):
    """Obtiene las ACL heredadas de los ancestros"""
    aces = []
    for anc in get_ancestors(conn, node_id):
        c = q(conn, """
            SELECT a.*, u.username AS u_name, g.name AS g_name
            FROM `acl_entries` a
            LEFT JOIN `users` u ON (a.principal_type='USER' AND a.principal_id=u.id)
            LEFT JOIN `groups` g ON (a.principal_type='GROUP' AND a.principal_id=g.id)
            WHERE a.node_id=%s AND a.applies_to_children=TRUE
            ORDER BY a.priority DESC, a.id ASC
        """, (anc,), True)
        aces.extend(c.fetchall())
    return aces

def check_permission(conn, node_id, user_id, required_mask):
    """Verifica si un usuario tiene los permisos requeridos sobre un nodo"""
    # Si el usuario es dueño, tiene permiso total
    c = q(conn, "SELECT owner FROM `nodes` WHERE id=%s", (node_id,), True)
    row = c.fetchone()
    
    if row and row['owner']:
        username = get_username_by_id(conn, user_id)
        if username and row['owner'] == username:
            return True
    
    # Reúne ACL locales + heredadas
    acls = fetch_local_acls(conn, node_id) + fetch_inherited_acls(conn, node_id)
    groups = set(get_user_groups(conn, user_id))
    
    decision = None
    acls.sort(key=lambda x: (-x['priority'], x['id']))
    
    for ace in acls:
        principal_match = (
            (ace['principal_type'] == 'USER' and ace['principal_id'] == user_id) or
            (ace['principal_type'] == 'GROUP' and ace['principal_id'] in groups)
        )
        
        if not principal_match:
            continue
        
        if (ace['perm_mask'] & required_mask) == 0:
            continue
        
        if not ace['is_allow']:
            return False
        else:
            decision = True
    
    return bool(decision)

# -------------------- Endpoint principal --------------------
@app.route('/')
def home():
    """Sirve el archivo index.html"""
    try:
        filepath = os.path.join(os.path.dirname(__file__), 'index.html')
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        try:
            with open('index.html', 'r', encoding='utf-8') as f:
                return f.read()
        except FileNotFoundError:
            return '''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Error - Archivo no encontrado</title>
</head>
<body>
    <h1>❌ Error 404</h1>
    <p>No se encontró <code>index.html</code></p>
    <p>Asegúrate de que esté en la misma carpeta que <code>app.py</code></p>
</body>
</html>''', 404

# -------------------- API de listado de nodos --------------------
@app.route('/api/nodes', methods=['GET'])
@app.route('/api/nodes/<int:parent_id>', methods=['GET'])
def list_nodes(parent_id=None):
    """Lista los nodos (archivos y carpetas)"""
    conn = get_conn()
    try:
        uid = get_current_user_id(conn)
        
        # Listar nodos raíz o de una carpeta específica
        if parent_id:
            # Verificar permiso LIST en la carpeta padre
            if not check_permission(conn, parent_id, uid, P_LIST):
                return jsonify(ok=False, message="Sin permiso para listar esta carpeta"), 403
            
            c = q(conn, """
                SELECT id, name, is_directory, parent_id, owner, size, created_at, modified_at
                FROM `nodes`
                WHERE parent_id=%s
                ORDER BY is_directory DESC, name ASC
            """, (parent_id,), True)
        else:
            # Nodos raíz (sin padre)
            c = q(conn, """
                SELECT id, name, is_directory, parent_id, owner, size, created_at, modified_at
                FROM `nodes`
                WHERE parent_id IS NULL
                ORDER BY is_directory DESC, name ASC
            """, (), True)
        
        nodes = []
        for row in c.fetchall():
            # Calcular permisos efectivos del usuario
            can_read = check_permission(conn, row['id'], uid, P_READ)
            can_write = check_permission(conn, row['id'], uid, P_WRITE)
            can_exec = check_permission(conn, row['id'], uid, P_EXEC)
            can_delete = check_permission(conn, row['id'], uid, P_DELETE)
            can_list = check_permission(conn, row['id'], uid, P_LIST)
            
            nodes.append({
                'id': row['id'],
                'name': row['name'],
                'is_directory': bool(row['is_directory']),
                'parent_id': row['parent_id'],
                'owner': row['owner'],
                'size': row['size'] or 0,
                'created_at': row['created_at'].isoformat() if isinstance(row['created_at'], datetime) else str(row['created_at']),
                'modified_at': row['modified_at'].isoformat() if isinstance(row['modified_at'], datetime) else str(row['modified_at']),
                'can_read': can_read,
                'can_write': can_write,
                'can_exec': can_exec,
                'can_delete': can_delete,
                'can_list': can_list
            })
        
        return jsonify(ok=True, nodes=nodes)
    
    except Exception as e:
        print(f"❌ Error en list_nodes: {e}")
        import traceback
        traceback.print_exc()
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

# -------------------- API de creación de nodos --------------------
@app.route('/api/nodes', methods=['POST'])
def create_node():
    """Crea un nuevo nodo (archivo o carpeta)"""
    conn = get_conn()
    try:
        payload = request.get_json(force=True)
        name = payload.get('name', '').strip()
        is_directory = payload.get('is_directory', False)
        parent_id = payload.get('parent_id')
        content = payload.get('content', '')
        
        if not name:
            return jsonify(ok=False, message="El nombre no puede estar vacío"), 400
        
        uid = get_current_user_id(conn)
        username = get_username_by_id(conn, uid)
        
        # Verificar permisos de escritura en la carpeta padre
        if parent_id:
            if not check_permission(conn, parent_id, uid, P_WRITE):
                return jsonify(ok=False, message="Sin permiso para crear en esta carpeta"), 403
        
        # Calcular tamaño para archivos
        size = len(content) if not is_directory and content else 0
        
        # Insertar el nodo
        c = q(conn, """
            INSERT INTO `nodes` (name, is_directory, parent_id, owner, content, size)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (name, is_directory, parent_id, username, content if not is_directory else None, size))
        
        conn.commit()
        new_id = c.lastrowid
        
        # Agregar ACL completo para el propietario
        q(conn, """
            INSERT INTO `acl_entries` 
            (node_id, principal_type, principal_id, perm_mask, is_allow, applies_to_children, priority)
            VALUES (%s, 'USER', %s, 31, TRUE, TRUE, 1000)
        """, (new_id, uid))
        conn.commit()
        
        tipo = "carpeta" if is_directory else "archivo"
        return jsonify(ok=True, message=f"{tipo.capitalize()} creado exitosamente", id=new_id)
    
    except mysql.connector.IntegrityError as e:
        print(f"❌ IntegrityError: {e}")
        return jsonify(ok=False, message="Ya existe un elemento con ese nombre"), 400
    except Exception as e:
        print(f"❌ Error en create_node: {e}")
        import traceback
        traceback.print_exc()
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

# -------------------- API de detalles de nodo --------------------
@app.route('/api/node/<int:node_id>/details', methods=['GET'])
def node_details(node_id):
    """Obtiene los detalles de un nodo"""
    conn = get_conn()
    try:
        uid = get_current_user_id(conn)
        
        c = q(conn, """
            SELECT id, name, is_directory, parent_id, owner, size, content, created_at, modified_at
            FROM `nodes`
            WHERE id=%s
        """, (node_id,), True)
        
        row = c.fetchone()
        if not row:
            return jsonify(ok=False, message="Nodo no encontrado"), 404
        
        # Calcular permisos
        can_read = check_permission(conn, node_id, uid, P_READ)
        can_write = check_permission(conn, node_id, uid, P_WRITE)
        can_exec = check_permission(conn, node_id, uid, P_EXEC)
        can_delete = check_permission(conn, node_id, uid, P_DELETE)
        can_list = check_permission(conn, node_id, uid, P_LIST)
        
        node = {
            'id': row['id'],
            'name': row['name'],
            'is_directory': bool(row['is_directory']),
            'parent_id': row['parent_id'],
            'owner': row['owner'],
            'size': row['size'] or 0,
            'content': row['content'] if can_read else None,
            'created_at': row['created_at'].isoformat() if isinstance(row['created_at'], datetime) else str(row['created_at']),
            'modified_at': row['modified_at'].isoformat() if isinstance(row['modified_at'], datetime) else str(row['modified_at']),
            'can_read': can_read,
            'can_write': can_write,
            'can_exec': can_exec,
            'can_delete': can_delete,
            'can_list': can_list
        }
        
        return jsonify(ok=True, node=node)
    
    except Exception as e:
        print(f"❌ Error en node_details: {e}")
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

# -------------------- API de actualización de nodo --------------------
@app.route('/api/node/<int:node_id>', methods=['PUT'])
def update_node(node_id):
    """Actualiza un nodo (renombrar, cambiar contenido)"""
    conn = get_conn()
    try:
        payload = request.get_json(force=True)
        uid = get_current_user_id(conn)
        
        # Verificar permisos de escritura
        if not check_permission(conn, node_id, uid, P_WRITE):
            return jsonify(ok=False, message="Sin permiso de escritura"), 403
        
        updates = []
        params = []
        
        if 'name' in payload:
            name = payload['name'].strip()
            if not name:
                return jsonify(ok=False, message="El nombre no puede estar vacío"), 400
            updates.append("name=%s")
            params.append(name)
        
        if 'content' in payload:
            content = payload['content']
            updates.append("content=%s")
            params.append(content)
            updates.append("size=%s")
            params.append(len(content) if content else 0)
        
        if not updates:
            return jsonify(ok=False, message="Nada que actualizar"), 400
        
        updates.append("modified_at=CURRENT_TIMESTAMP")
        params.append(node_id)
        
        sql = f"UPDATE `nodes` SET {', '.join(updates)} WHERE id=%s"
        q(conn, sql, tuple(params))
        conn.commit()
        
        return jsonify(ok=True, message="Actualizado exitosamente")
    
    except mysql.connector.IntegrityError:
        return jsonify(ok=False, message="Ya existe un elemento con ese nombre"), 400
    except Exception as e:
        print(f"❌ Error en update_node: {e}")
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

# -------------------- API de eliminación de nodo --------------------
@app.route('/api/node/<int:node_id>', methods=['DELETE'])
def delete_node(node_id):
    """Elimina un nodo"""
    conn = get_conn()
    try:
        uid = get_current_user_id(conn)
        
        # Verificar permisos de eliminación
        if not check_permission(conn, node_id, uid, P_DELETE):
            return jsonify(ok=False, message="Sin permiso para eliminar"), 403
        
        q(conn, "DELETE FROM `nodes` WHERE id=%s", (node_id,))
        conn.commit()
        
        return jsonify(ok=True, message="Eliminado exitosamente")
    
    except Exception as e:
        print(f"❌ Error en delete_node: {e}")
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

# -------------------- API de breadcrumb --------------------
@app.route('/api/breadcrumb/<int:node_id>', methods=['GET'])
def breadcrumb(node_id):
    """Obtiene la ruta completa de un nodo"""
    conn = get_conn()
    try:
        path = []
        current = node_id
        visited = set()
        
        while current and current not in visited:
            visited.add(current)
            c = q(conn, "SELECT id, name, parent_id FROM `nodes` WHERE id=%s", (current,), True)
            row = c.fetchone()
            
            if not row:
                break
            
            path.insert(0, {'id': row['id'], 'name': row['name']})
            current = row['parent_id']
        
        return jsonify(ok=True, path=path)
    
    except Exception as e:
        print(f"❌ Error en breadcrumb: {e}")
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

# -------------------- API de usuarios --------------------
@app.route('/api/users', methods=['GET'])
def list_users():
    """Lista todos los usuarios"""
    conn = get_conn()
    try:
        c = q(conn, "SELECT id, username, display_name FROM `users` ORDER BY username", (), True)
        users = c.fetchall()
        return jsonify(ok=True, users=users)
    except Exception as e:
        print(f"❌ Error en list_users: {e}")
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

@app.route('/api/users', methods=['POST'])
def create_user():
    """Crea un nuevo usuario"""
    conn = get_conn()
    try:
        payload = request.get_json(force=True)
        username = payload.get('username', '').strip()
        
        if not username:
            return jsonify(ok=False, message="El nombre de usuario no puede estar vacío"), 400
        
        c = q(conn, "INSERT INTO `users` (username, display_name) VALUES (%s, %s)", 
              (username, username))
        conn.commit()
        
        return jsonify(ok=True, message="Usuario creado exitosamente", id=c.lastrowid)
    
    except mysql.connector.IntegrityError:
        return jsonify(ok=False, message="El usuario ya existe"), 400
    except Exception as e:
        print(f"❌ Error en create_user: {e}")
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

# -------------------- API de grupos --------------------
@app.route('/api/groups', methods=['GET'])
def list_groups():
    """Lista todos los grupos"""
    conn = get_conn()
    try:
        c = q(conn, "SELECT id, name, description FROM `groups` ORDER BY name", (), True)
        groups = c.fetchall()
        return jsonify(ok=True, groups=groups)
    except Exception as e:
        print(f"❌ Error en list_groups: {e}")
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

@app.route('/api/groups', methods=['POST'])
def create_group():
    """Crea un nuevo grupo"""
    conn = get_conn()
    try:
        payload = request.get_json(force=True)
        name = payload.get('name', '').strip()
        description = payload.get('description', '')
        
        if not name:
            return jsonify(ok=False, message="El nombre del grupo no puede estar vacío"), 400
        
        c = q(conn, "INSERT INTO `groups` (name, description) VALUES (%s, %s)", 
              (name, description))
        conn.commit()
        
        return jsonify(ok=True, message="Grupo creado exitosamente", id=c.lastrowid)
    
    except mysql.connector.IntegrityError:
        return jsonify(ok=False, message="El grupo ya existe"), 400
    except Exception as e:
        print(f"❌ Error en create_group: {e}")
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

# -------------------- API de ACL --------------------
@app.route('/api/node/<int:node_id>/acl', methods=['POST'])
def add_acl(node_id):
    """Añade una entrada ACL a un nodo"""
    conn = get_conn()
    try:
        payload = request.get_json(force=True)
        principal_type = payload.get('principal_type')
        principal_id = payload.get('principal_id')
        perm_mask = payload.get('perm_mask')
        is_allow = payload.get('is_allow', True)
        applies_to_children = payload.get('applies_to_children', False)
        priority = payload.get('priority', 100)
        
        q(conn, """
            INSERT INTO `acl_entries` 
            (node_id, principal_type, principal_id, perm_mask, is_allow, applies_to_children, priority)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (node_id, principal_type, principal_id, perm_mask, is_allow, applies_to_children, priority))
        
        conn.commit()
        return jsonify(ok=True, message="Permiso añadido exitosamente")
    
    except Exception as e:
        print(f"❌ Error en add_acl: {e}")
        return jsonify(ok=False, message=str(e)), 500
    finally:
        conn.close()

# -------------------- Manejo de errores --------------------
@app.errorhandler(404)
def not_found(error):
    return jsonify(ok=False, message="Recurso no encontrado"), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify(ok=False, message="Error interno del servidor"), 500

# -------------------- Ejecución --------------------

if __name__ == '__main__':
    print("=" * 60)
    print("  🗂️  Sistema de Archivos con ACL")
    print("=" * 60)
    print(f"  🌐 Servidor: http://localhost:5000")
    print(f"  💾 Base de datos: {DB_CONFIG['database']}@{DB_CONFIG['host']}")
    print(f"  👤 Usuario por defecto: root")
    print("=" * 60)
    print("  Presiona Ctrl+C para detener")
    print("=" * 60)
    app.run(debug=True, host='0.0.0.0', port=5000)