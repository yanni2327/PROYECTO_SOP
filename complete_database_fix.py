# -*- coding: utf-8 -*-
import mysql.connector

DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'mireinamariana',  # ← CAMBIA TU CONTRASEÑA
    'database': 'filesystem_db'
}

def complete_database_fix():
    """Repara completamente la base de datos"""
    try:
        print("🔍 Conectando a filesystem_db...")
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        
        # 1. Reparar tabla groups
        print("\n📋 Verificando tabla 'groups'...")
        cursor.execute("DESCRIBE `groups`")
        groups_columns = [row[0] for row in cursor.fetchall()]
        
        if 'description' not in groups_columns:
            print("  ⚠️  Añadiendo columna 'description'...")
            cursor.execute("ALTER TABLE `groups` ADD COLUMN `description` TEXT AFTER `name`")
            conn.commit()
            print("  ✅ Columna 'description' añadida")
        else:
            print("  ✅ Columna 'description' existe")
        
        # 2. Reparar tabla nodes
        print("\n📋 Verificando tabla 'nodes'...")
        cursor.execute("DESCRIBE `nodes`")
        nodes_columns = [row[0] for row in cursor.fetchall()]
        
        if 'size' not in nodes_columns:
            print("  ⚠️  Añadiendo columna 'size'...")
            cursor.execute("ALTER TABLE `nodes` ADD COLUMN `size` BIGINT DEFAULT 0 AFTER `content`")
            conn.commit()
            print("  ✅ Columna 'size' añadida")
        else:
            print("  ✅ Columna 'size' existe")
        
        if 'modified_at' not in nodes_columns:
            print("  ⚠️  Añadiendo columna 'modified_at'...")
            cursor.execute("""
                ALTER TABLE `nodes` 
                ADD COLUMN `modified_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            """)
            conn.commit()
            print("  ✅ Columna 'modified_at' añadida")
        else:
            print("  ✅ Columna 'modified_at' existe")
        
        # 3. Actualizar tamaños de archivos
        print("\n🔄 Actualizando tamaños de archivos...")
        cursor.execute("""
            UPDATE `nodes` 
            SET size = CASE 
                WHEN content IS NOT NULL THEN LENGTH(content)
                ELSE 0
            END
            WHERE is_directory = FALSE
        """)
        conn.commit()
        print("  ✅ Tamaños actualizados")
        
        # 4. Verificar usuario root
        print("\n👤 Verificando usuario 'root'...")
        cursor.execute("SELECT id FROM `users` WHERE username = 'root'")
        root_user = cursor.fetchone()
        
        if not root_user:
            print("  ⚠️  Creando usuario 'root'...")
            cursor.execute("INSERT INTO `users` (username, display_name) VALUES ('root', 'Administrador')")
            conn.commit()
            root_id = cursor.lastrowid
            print(f"  ✅ Usuario 'root' creado (ID: {root_id})")
        else:
            root_id = root_user[0]
            print(f"  ✅ Usuario 'root' existe (ID: {root_id})")
        
        # 5. Verificar grupo admins
        print("\n👥 Verificando grupo 'admins'...")
        cursor.execute("SELECT id FROM `groups` WHERE name = 'admins'")
        admins_group = cursor.fetchone()
        
        if not admins_group:
            print("  ⚠️  Creando grupo 'admins'...")
            cursor.execute("INSERT INTO `groups` (name, description) VALUES ('admins', 'Administradores del sistema')")
            conn.commit()
            admins_id = cursor.lastrowid
            print(f"  ✅ Grupo 'admins' creado (ID: {admins_id})")
        else:
            admins_id = admins_group[0]
            print(f"  ✅ Grupo 'admins' existe (ID: {admins_id})")
        
        # 6. Añadir root a admins
        cursor.execute("SELECT * FROM `user_groups` WHERE user_id=%s AND group_id=%s", (root_id, admins_id))
        if not cursor.fetchone():
            print("\n🔗 Añadiendo 'root' al grupo 'admins'...")
            cursor.execute("INSERT INTO `user_groups` (user_id, group_id) VALUES (%s, %s)", (root_id, admins_id))
            conn.commit()
            print("  ✅ Relación creada")
        else:
            print("  ✅ 'root' ya está en 'admins'")
        
        # 7. Resumen final
        print("\n" + "="*50)
        print("  RESUMEN FINAL")
        print("="*50)
        
        cursor.execute("SELECT COUNT(*) FROM `users`")
        print(f"👤 Usuarios: {cursor.fetchone()[0]}")
        
        cursor.execute("SELECT COUNT(*) FROM `groups`")
        print(f"👥 Grupos: {cursor.fetchone()[0]}")
        
        cursor.execute("SELECT COUNT(*) FROM `nodes`")
        print(f"📁 Nodos: {cursor.fetchone()[0]}")
        
        cursor.execute("SELECT COUNT(*) FROM `acl_entries`")
        print(f"🔒 Entradas ACL: {cursor.fetchone()[0]}")
        
        print("\n✅ Base de datos completamente reparada")
        print("🚀 Inicia la aplicación con: python app.py")
        
        cursor.close()
        conn.close()
        
    except mysql.connector.Error as err:
        print(f"❌ Error: {err}")
        import traceback
        traceback.print_exc()
        return False
    
    return True

if __name__ == '__main__':
    print("="*50)
    print("  REPARACIÓN COMPLETA DE BASE DE DATOS")
    print("="*50)
    complete_database_fix()
