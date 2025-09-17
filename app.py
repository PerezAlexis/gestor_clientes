from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
import datetime
from functools import wraps
import pandas as pd
import matplotlib
matplotlib.use('Agg')  # usar backend sin GUI
import matplotlib.pyplot as plt
import os

app = Flask(__name__)
app.secret_key = "secreto123"  # 🔒 clave para sesiones

# -----------------------
# Conexión DB
# -----------------------
def get_db_connection():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn

# -----------------------
# Crear tablas si no existen
# -----------------------
def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Tabla usuarios
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')
    cursor.execute("INSERT OR IGNORE INTO usuarios (id, username, password) VALUES (1, 'admin', '1234')")

    # Tabla clientes
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            telefono TEXT NOT NULL,
            email TEXT
        )
    ''')

    # Tabla reparaciones
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reparaciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            equipo TEXT NOT NULL,
            problema TEXT NOT NULL,
            estado TEXT NOT NULL,
            fecha_ingreso TEXT NOT NULL,
            fecha_entrega TEXT,
            FOREIGN KEY (cliente_id) REFERENCES clientes (id)
        )
    ''')

    conn.commit()
    conn.close()

# Inicializamos DB
init_db()

# -----------------------
# Decorador login requerido
# -----------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'usuario' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# -----------------------
# RUTA BASE → LOGIN
# -----------------------
@app.route('/')
def home():
    return redirect(url_for('login'))

# -----------------------
# LOGIN y LOGOUT
# -----------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM usuarios WHERE username=? AND password=?",
                            (username, password)).fetchone()
        conn.close()

        if user:
            session['usuario'] = user['username']
            return redirect(url_for('index'))
        else:
            return render_template('login.html', error="Usuario o contraseña incorrectos")

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# -----------------------
# DASHBOARD
# -----------------------
@app.route('/index')
@login_required
def index():
    conn = get_db_connection()
    total_clientes = conn.execute('SELECT COUNT(*) FROM clientes').fetchone()[0]
    total_reparaciones = conn.execute('SELECT COUNT(*) FROM reparaciones').fetchone()[0]
    pendientes = conn.execute("SELECT COUNT(*) FROM reparaciones WHERE estado != 'Entregado'").fetchone()[0]
    entregadas = conn.execute("SELECT COUNT(*) FROM reparaciones WHERE estado = 'Entregado'").fetchone()[0]

    # --- Gráfico resumen ---
    data = {
        'Métrica': ['Clientes', 'Reparaciones', 'Pendientes', 'Entregadas'],
        'Cantidad': [total_clientes, total_reparaciones, pendientes, entregadas]
    }
    df = pd.DataFrame(data)
    img_path = os.path.join('static', 'grafico.png')
    plt.figure(figsize=(6, 4))
    plt.bar(df['Métrica'], df['Cantidad'], color=['blue', 'green', 'orange', 'black'])
    plt.title("Resumen Taller")
    plt.tight_layout()
    plt.savefig(img_path)
    plt.close()

    # --- Gráfico problemas ---
    df_problemas = pd.read_sql_query("SELECT problema FROM reparaciones", conn)
    problema_chart = None
    if not df_problemas.empty:
        counts = df_problemas['problema'].value_counts()
        plt.figure(figsize=(5, 5))
        counts.plot(kind='pie', autopct='%1.1f%%', startangle=90, cmap="Set2")
        plt.title("Problemas más comunes")
        plt.ylabel("")
        plt.tight_layout()
        problema_chart = 'problemas.png'
        plt.savefig(os.path.join('static', problema_chart))
        plt.close()

    conn.close()

    return render_template('index.html',
                           total_clientes=total_clientes,
                           total_reparaciones=total_reparaciones,
                           pendientes=pendientes,
                           entregadas=entregadas,
                           grafico='grafico.png',
                           problema_chart=problema_chart)

# -----------------------
# CRUD CLIENTES
# -----------------------
@app.route('/clientes')
@login_required
def clientes():
    q = request.args.get('q', '')  
    conn = get_db_connection()
    if q:
        clientes = conn.execute(
            "SELECT * FROM clientes WHERE nombre LIKE ? OR telefono LIKE ?",
            (f"%{q}%", f"%{q}%")
        ).fetchall()
    else:
        clientes = conn.execute('SELECT * FROM clientes').fetchall()
    conn.close()
    return render_template('clientes.html', clientes=clientes, q=q)

@app.route('/clientes/add', methods=['POST'])
@login_required
def add_cliente():
    nombre = request.form['nombre']
    telefono = request.form['telefono']
    email = request.form['email']
    conn = get_db_connection()
    conn.execute('INSERT INTO clientes (nombre, telefono, email) VALUES (?, ?, ?)',
                 (nombre, telefono, email))
    conn.commit()
    conn.close()
    return redirect(url_for('clientes'))

@app.route('/clientes/delete/<int:id>', methods=['POST'])
@login_required
def delete_cliente(id):
    conn = get_db_connection()
    conn.execute('DELETE FROM clientes WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('clientes'))

@app.route('/clientes/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_cliente(id):
    conn = get_db_connection()
    cliente = conn.execute('SELECT * FROM clientes WHERE id = ?', (id,)).fetchone()
    if request.method == 'POST':
        nombre = request.form['nombre']
        telefono = request.form['telefono']
        email = request.form['email']
        conn.execute('UPDATE clientes SET nombre=?, telefono=?, email=? WHERE id=?',
                     (nombre, telefono, email, id))
        conn.commit()
        conn.close()
        return redirect(url_for('clientes'))
    conn.close()
    return render_template('edit_cliente.html', cliente=cliente)

# -----------------------
# CRUD REPARACIONES
# -----------------------
@app.route('/reparaciones')
@login_required
def reparaciones():
    q = request.args.get('q', '')  
    conn = get_db_connection()
    if q:
        reparaciones = conn.execute('''
            SELECT r.id, c.nombre, r.equipo, r.problema, r.estado, r.fecha_ingreso, r.fecha_entrega
            FROM reparaciones r
            JOIN clientes c ON r.cliente_id = c.id
            WHERE c.nombre LIKE ? OR r.equipo LIKE ? OR r.estado LIKE ?
        ''', (f"%{q}%", f"%{q}%", f"%{q}%")).fetchall()
    else:
        reparaciones = conn.execute('''
            SELECT r.id, c.nombre, r.equipo, r.problema, r.estado, r.fecha_ingreso, r.fecha_entrega
            FROM reparaciones r
            JOIN clientes c ON r.cliente_id = c.id
        ''').fetchall()
    clientes = conn.execute('SELECT * FROM clientes').fetchall()
    conn.close()
    return render_template('reparaciones.html', reparaciones=reparaciones, clientes=clientes, q=q)

@app.route('/reparaciones/add', methods=['POST'])
@login_required
def add_reparacion():
    cliente_id = request.form['cliente_id']
    equipo = request.form['equipo']
    problema = request.form['problema']
    estado = request.form['estado']
    fecha_ingreso = request.form['fecha_ingreso']
    fecha_entrega = request.form['fecha_entrega']
    conn = get_db_connection()
    conn.execute('''
        INSERT INTO reparaciones (cliente_id, equipo, problema, estado, fecha_ingreso, fecha_entrega)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (cliente_id, equipo, problema, estado, fecha_ingreso, fecha_entrega))
    conn.commit()
    conn.close()
    return redirect(url_for('reparaciones'))

@app.route('/reparaciones/delete/<int:id>', methods=['POST'])
@login_required
def delete_reparacion(id):
    conn = get_db_connection()
    conn.execute('DELETE FROM reparaciones WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('reparaciones'))

@app.route('/reparaciones/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_reparacion(id):
    conn = get_db_connection()
    reparacion = conn.execute('SELECT * FROM reparaciones WHERE id = ?', (id,)).fetchone()
    clientes = conn.execute('SELECT * FROM clientes').fetchall()
    if request.method == 'POST':
        cliente_id = request.form['cliente_id']
        equipo = request.form['equipo']
        problema = request.form['problema']
        estado = request.form['estado']
        fecha_ingreso = request.form['fecha_ingreso']
        fecha_entrega = request.form['fecha_entrega']
        conn.execute('''
            UPDATE reparaciones
            SET cliente_id=?, equipo=?, problema=?, estado=?, fecha_ingreso=?, fecha_entrega=?
            WHERE id=?
        ''', (cliente_id, equipo, problema, estado, fecha_ingreso, fecha_entrega, id))
        conn.commit()
        conn.close()
        return redirect(url_for('reparaciones'))
    conn.close()
    return render_template('edit_reparacion.html', reparacion=reparacion, clientes=clientes)

# -----------------------
# Marcar reparación como entregada
# -----------------------
@app.route('/reparaciones/terminar/<int:id>', methods=['POST'])
@login_required
def terminar_reparacion(id):
    fecha_hoy = datetime.date.today().isoformat()
    conn = get_db_connection()
    conn.execute('UPDATE reparaciones SET estado=?, fecha_entrega=? WHERE id=?',
                 ('Entregado', fecha_hoy, id))
    conn.commit()
    conn.close()
    return redirect(url_for('reparaciones'))

# -----------------------
# Cambiar estado desde dropdown
# -----------------------
@app.route('/reparaciones/estado/<int:id>', methods=['POST'])
@login_required
def cambiar_estado_reparacion(id):
    nuevo_estado = request.form['estado']
    conn = get_db_connection()
    conn.execute('UPDATE reparaciones SET estado=? WHERE id=?', (nuevo_estado, id))
    conn.commit()
    conn.close()
    return redirect(url_for('reparaciones'))

# -----------------------
# Arrancar servidor
# -----------------------
if __name__ == '__main__':
    print(">>> Servidor Flask iniciando en http://127.0.0.1:5000")
    app.run(debug=True)
