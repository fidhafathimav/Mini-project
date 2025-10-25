from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import mysql.connector
import json
import datetime
import hashlib
import os
from functools import wraps

app = Flask(__name__, static_folder='.', static_url_path='')
app.secret_key = "my_secret_123"   # simple example

# ✅ MySQL connection
try:
    db = mysql.connector.connect(
        host="localhost",
        user="root",
        password="sql@password123",  # put your real MySQL password
        database="bus_tracking",
        port=3306
    )
    cursor = db.cursor()
    print("✅ Database connected successfully")
except mysql.connector.Error as err:
    print(f"❌ Database connection failed: {err}")
    # Create a mock database for development
    db = None
    cursor = None

# Mock data for development (when database is not available)
mock_buses = [
    {"id": "1", "bus_number": "24A", "route": "Marathahalli → Majestic", "lat": 12.9716, "lng": 77.5946, "status": "On Time", "updated_at": "2025-01-27 10:30:00"},
    {"id": "2", "bus_number": "18B", "route": "BTM → KR Market", "lat": 12.9166, "lng": 77.6101, "status": "Delayed", "updated_at": "2025-01-27 10:25:00"},
    {"id": "3", "bus_number": "45D", "route": "Silk Board → Shivajinagar", "lat": 12.8994, "lng": 77.6223, "status": "On Time", "updated_at": "2025-01-27 10:28:00"},
    {"id": "4", "bus_number": "12C", "route": "Whitefield → City Center", "lat": 12.9698, "lng": 77.7500, "status": "On Time", "updated_at": "2025-01-27 10:32:00"},
    {"id": "5", "bus_number": "33E", "route": "Electronic City → Majestic", "lat": 12.8456, "lng": 77.6603, "status": "Delayed", "updated_at": "2025-01-27 10:20:00"}
]

# Helper: normalize a requested role to what the DB accepts
def normalize_role_for_db(requested_role: str) -> str:
    desired = requested_role if requested_role in ("passenger", "conductor", "admin") else "passenger"
    if not (db and cursor):
        return desired
    try:
        cursor.execute("SHOW COLUMNS FROM users LIKE 'role'")
        row = cursor.fetchone()
        if not row:
            return desired
        type_str = str(row[1] or "")  # e.g., "enum('passenger','driver','admin')"
        enum_vals = []
        if type_str.lower().startswith("enum(") and type_str.endswith(")"):
            inner = type_str[type_str.find('(')+1:-1]
            enum_vals = [v.strip().strip("'") for v in inner.split(',')]
        if desired in enum_vals:
            return desired
        # Map conductor->driver if DB uses 'driver'
        if desired == "conductor" and "driver" in enum_vals:
            return "driver"
        # Fallback to passenger if desired not supported
        if "passenger" in enum_vals:
            return "passenger"
        # Last resort: return first enum value if present
        return enum_vals[0] if enum_vals else desired
    except Exception:
        return desired

# Authentication decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user_role = session.get('role')
            # Treat legacy 'driver' as 'conductor' for access control
            effective_role = 'conductor' if user_role == 'driver' else user_role
            # Also allow direct match if route allows 'driver'
            if effective_role not in allowed_roles and user_role not in allowed_roles:
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return wrapper
    return decorator

# Home Page
@app.route("/")
def home():
    return render_template("index.html")

# Serve static files
@app.route("/map")
def map_page():
    return render_template("map.html")

# Additional pages moved into templates
@app.route("/routes")
def routes_page():
    return render_template("routes.html")

@app.route("/contact", methods=["GET", "POST"])
def contact_page():
    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email")
        message = request.form.get("message")
        print(f"📩 Contact form: {name} <{email}>: {message}")
        return "<h3>Thanks for reaching out! We'll get back to you soon.</h3><a href='/'>&larr; Back</a>"
    return render_template("contact.html")

@app.route("/passenger")
def passenger_page():
    # Passenger page can be accessed by anyone (logged in or not)
    user_name = session.get("user", "Guest")
    return render_template("passenger.html", user=user_name)

@app.route("/notifications")
@login_required
def notifications_page():
    return render_template("notifications.html", user=session.get("user"))

@app.route("/passenger/trips")
@login_required
def passenger_trips_page():
    return render_template("trip_history.html", user=session.get("user"))

# API route for passenger trip history
@app.route('/api/passenger/trips')
@login_required
def get_passenger_trips():
    """Get passenger trip history"""
    trips = []
    user_id = session.get('user_id')
    
    if db and cursor:
        try:
            cursor.execute("""
                SELECT t.id, t.start_time, t.end_time, t.status, t.passenger_count,
                       b.bus_number, r.route_name, r.start_location, r.end_location
                FROM passenger_trips pt
                JOIN trips t ON pt.trip_id = t.id
                JOIN buses b ON t.bus_id = b.id
                JOIN routes r ON t.route_id = r.id
                WHERE pt.passenger_id = %s
                ORDER BY t.start_time DESC LIMIT 50
            """, (user_id,))
            
            for trip in cursor.fetchall():
                trips.append({
                    'id': trip[0],
                    'route': f"{trip[7]} → {trip[8]}" if trip[7] and trip[8] else trip[6],
                    'bus_number': trip[5],
                    'start_time': trip[1].strftime('%Y-%m-%d %H:%M:%S') if trip[1] else None,
                    'end_time': trip[2].strftime('%Y-%m-%d %H:%M:%S') if trip[2] else None,
                    'status': trip[3],
                    'distance': '15.2 km',  # Mock distance
                    'fare': '₹25',  # Mock fare
                    'boarding_stop': trip[7] or 'Unknown',
                    'alighting_stop': trip[8] or 'Unknown'
                })
        except Exception as e:
            print(f"Error loading passenger trips: {e}")
    
    # Return mock data if no database trips found
    if not trips:
        trips = [
            {
                'id': 1,
                'route': 'Marathahalli → Majestic',
                'bus_number': '24A',
                'start_time': '2025-01-27 08:30:00',
                'end_time': '2025-01-27 09:15:00',
                'status': 'completed',
                'distance': '15.2 km',
                'fare': '₹25',
                'boarding_stop': 'Marathahalli Bus Stop',
                'alighting_stop': 'Majestic Bus Station'
            },
            {
                'id': 2,
                'route': 'Majestic → Marathahalli',
                'bus_number': '24A',
                'start_time': '2025-01-27 18:00:00',
                'end_time': '2025-01-27 18:45:00',
                'status': 'completed',
                'distance': '15.2 km',
                'fare': '₹25',
                'boarding_stop': 'Majestic Bus Station',
                'alighting_stop': 'Marathahalli Bus Stop'
            }
        ]
    
    return jsonify(trips)

@app.route("/conductor")
@login_required
@role_required('conductor', 'admin')
def conductor_page():
    return render_template("conductor.html")

@app.route("/admin")
@login_required
@role_required('admin')
def admin_page():
    return render_template("admin_dashboard.html")

# ---------------------- Admin APIs ----------------------
@app.route('/admin/routes', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def admin_routes():
    if request.method == 'POST':
        route_number = request.form.get('route_number')
        route_name = request.form.get('route_name')
        start_location = request.form.get('start_location')
        end_location = request.form.get('end_location')
        if db and cursor:
            cursor.execute("""
                INSERT INTO routes (route_number, route_name, start_location, end_location)
                VALUES (%s, %s, %s, %s)
            """, (route_number, route_name, start_location, end_location))
            db.commit()
        return redirect(url_for('admin_routes'))
    # GET
    routes = []
    if db and cursor:
        cursor.execute("SELECT id, route_number, route_name, start_location, end_location, status FROM routes ORDER BY id DESC")
        for r in cursor.fetchall():
            routes.append({
                'id': r[0], 'route_number': r[1], 'route_name': r[2],
                'start_location': r[3], 'end_location': r[4], 'status': r[5]
            })
    return jsonify(routes)

@app.route('/admin/routes/<int:route_id>', methods=['DELETE'])
@login_required
@role_required('admin')
def admin_delete_route(route_id: int):
    if db and cursor:
        cursor.execute("DELETE FROM routes WHERE id=%s", (route_id,))
        db.commit()
    return jsonify({'success': True})

@app.route('/admin/buses', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def admin_buses():
    if request.method == 'POST':
        bus_number = request.form.get('bus_number')
        route = request.form.get('route')
        status = request.form.get('status', 'On Time')
        if db and cursor:
            cursor.execute("""
                INSERT INTO buses (bus_number, route, lat, lng, status)
                VALUES (%s, %s, %s, %s, %s)
            """, (bus_number, route, 0.0, 0.0, status))
            db.commit()
        return redirect(url_for('admin_buses'))
    # GET
    buses = []
    if db and cursor:
        cursor.execute("SELECT id, bus_number, route, lat, lng, status, occupancy, sos_active FROM buses ORDER BY id DESC")
        for b in cursor.fetchall():
            buses.append({
                'id': b[0], 'bus_number': b[1], 'route': b[2], 'lat': float(b[3]), 'lng': float(b[4]),
                'status': b[5], 'occupancy': b[6], 'sos_active': int(b[7])
            })
    return jsonify(buses)

@app.route('/admin/buses/<int:bus_id>', methods=['DELETE'])
@login_required
@role_required('admin')
def admin_delete_bus(bus_id: int):
    if db and cursor:
        cursor.execute("DELETE FROM buses WHERE id=%s", (bus_id,))
        db.commit()
    return jsonify({'success': True})

# API Routes for Bus Tracking
@app.route("/api/locations")
def get_bus_locations():
    """Get all bus locations for the map"""
    if db and cursor:
        try:
            cursor.execute("""
                SELECT id, bus_number, route, lat, lng, status, updated_at 
                FROM buses 
                WHERE updated_at > DATE_SUB(NOW(), INTERVAL 1 HOUR)
                ORDER BY updated_at DESC
            """)
            buses = cursor.fetchall()
            result = []
            for bus in buses:
                result.append({
                    "id": str(bus[0]),
                    "bus_number": bus[1],
                    "route": bus[2],
                    "lat": float(bus[3]),
                    "lng": float(bus[4]),
                    "status": bus[5],
                    "updated_at": bus[6].strftime("%Y-%m-%d %H:%M:%S")
                })
            return jsonify(result)
        except Exception as e:
            print(f"Database error: {e}")
            return jsonify(mock_buses)
    else:
        return jsonify(mock_buses)

@app.route("/api/routes")
def get_routes():
    """Get all available bus routes"""
    routes = [
        {"id": 1, "number": "24A", "name": "Marathahalli → Majestic", "status": "Active"},
        {"id": 2, "number": "18B", "name": "BTM → KR Market", "status": "Active"},
        {"id": 3, "number": "45D", "name": "Silk Board → Shivajinagar", "status": "Active"},
        {"id": 4, "number": "12C", "name": "Whitefield → City Center", "status": "Active"},
        {"id": 5, "number": "33E", "name": "Electronic City → Majestic", "status": "Active"}
    ]
    return jsonify(routes)

@app.route("/api/bus/<bus_id>")
def get_bus_details(bus_id):
    """Get details for a specific bus"""
    if db and cursor:
        try:
            cursor.execute("SELECT * FROM buses WHERE id = %s", (bus_id,))
            bus = cursor.fetchone()
            if bus:
                return jsonify({
                    "id": bus[0],
                    "bus_number": bus[1],
                    "route": bus[2],
                    "lat": bus[3],
                    "lng": bus[4],
                    "status": bus[5],
                    "updated_at": bus[6]
                })
        except Exception as e:
            print(f"Database error: {e}")
    
    # Return mock data if database not available
    for bus in mock_buses:
        if bus["id"] == bus_id:
            return jsonify(bus)
    
    return jsonify({"error": "Bus not found"}), 404

@app.route("/api/update-location", methods=["POST"])
@login_required
def update_bus_location():
    """Update bus location (for conductors/drivers)"""
    data = request.get_json()
    bus_id = data.get("bus_id")
    lat = data.get("lat")
    lng = data.get("lng")
    
    if not all([bus_id, lat, lng]):
        return jsonify({"error": "Missing required fields"}), 400
    
    if db and cursor:
        try:
            cursor.execute("""
                UPDATE buses 
                SET lat = %s, lng = %s, updated_at = NOW() 
                WHERE id = %s
            """, (lat, lng, bus_id))
            db.commit()
            
            return jsonify({"success": True, "message": "Location updated"})
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    else:
        # Update mock data
        for bus in mock_buses:
            if bus["id"] == bus_id:
                bus["lat"] = lat
                bus["lng"] = lng
                bus["updated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                break
        
        return jsonify({"success": True, "message": "Location updated (mock)"})

@app.route('/driver/update', methods=['POST'])
@login_required
@role_required('conductor', 'admin')
def driver_update():
    data = request.get_json() or {}
    bus_id = data.get('bus_id')
    status = data.get('status')
    occupancy = data.get('occupancy')  # Low, Medium, Full
    lat = data.get('lat')
    lng = data.get('lng')
    if db and cursor and bus_id:
        sets = []
        params = []
        if status:
            sets.append('status=%s'); params.append(status)
        if occupancy:
            sets.append('occupancy=%s'); params.append(occupancy)
        if lat is not None and lng is not None:
            sets.append('lat=%s'); params.append(lat)
            sets.append('lng=%s'); params.append(lng)
            sets.append('updated_at=NOW()')
        if sets:
            query = f"UPDATE buses SET {', '.join(sets)} WHERE id=%s"
            params.append(bus_id)
            cursor.execute(query, tuple(params))
            db.commit()
        return jsonify({'success': True})
    return jsonify({'error': 'Invalid request'}), 400

@app.route('/driver/sos', methods=['POST'])
@login_required
@role_required('conductor', 'admin')
def driver_sos():
    data = request.get_json() or {}
    bus_id = data.get('bus_id')
    active = bool(data.get('active', True))
    if db and cursor and bus_id:
        cursor.execute("UPDATE buses SET sos_active=%s WHERE id=%s", (1 if active else 0, bus_id))
        db.commit()
        return jsonify({'success': True, 'active': active})
    return jsonify({'error': 'Invalid request'}), 400

# ---------------------- ETA API ----------------------
def _haversine_km(lat1, lon1, lat2, lon2):
    from math import radians, sin, cos, sqrt, atan2
    R = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    return R * c

@app.route('/api/eta')
def eta():
    bus_id = request.args.get('bus_id')
    stop_lat = request.args.get('stop_lat', type=float)
    stop_lng = request.args.get('stop_lng', type=float)
    if not (bus_id and stop_lat is not None and stop_lng is not None):
        return jsonify({'error': 'bus_id, stop_lat, stop_lng required'}), 400
    lat = lng = None
    if db and cursor:
        cursor.execute("SELECT lat, lng FROM buses WHERE id=%s", (bus_id,))
        row = cursor.fetchone()
        if row:
            lat, lng = float(row[0]), float(row[1])
    if lat is None:
        for b in mock_buses:
            if b['id'] == str(bus_id):
                lat, lng = b['lat'], b['lng']
                break
    if lat is None:
        return jsonify({'error': 'Bus not found'}), 404
    distance_km = _haversine_km(lat, lng, stop_lat, stop_lng)
    avg_speed_kmh = 20.0
    eta_minutes = int((distance_km / avg_speed_kmh) * 60)
    return jsonify({'distance_km': round(distance_km, 2), 'eta_min': max(eta_minutes, 1)})

# ---------------------- Enhanced Admin APIs ----------------------
@app.route('/admin/drivers', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def admin_drivers():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        password = request.form.get('password', 'driver123')
        if db and cursor:
            password_hash = hashlib.md5(password.encode()).hexdigest()
            # Ensure role value matches DB schema
            driver_role = normalize_role_for_db('conductor')
            # Detect optional phone column
            cursor.execute("SHOW COLUMNS FROM users LIKE 'phone'")
            phone_column_exists = cursor.fetchone() is not None
            if phone_column_exists:
                cursor.execute(
                    "INSERT INTO users (name, email, phone, password, role) VALUES (%s, %s, %s, %s, %s)",
                    (name, email, phone, password_hash, driver_role)
                )
            else:
                cursor.execute(
                    "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, %s)",
                    (name, email, password_hash, driver_role)
                )
            db.commit()
        return redirect(url_for('admin_drivers'))
    # GET - Updated to join with driver table
    drivers = []
    if db and cursor:
        cursor.execute("""
            SELECT u.id, u.name, u.email, u.phone, u.created_at, 
                   d.license_number, d.license_expiry, d.assigned_bus, d.status,
                   b.bus_number, b.route
            FROM users u 
            LEFT JOIN driver d ON u.id = d.user_id 
            LEFT JOIN buses b ON d.assigned_bus = b.id
            WHERE u.role='conductor' 
            ORDER BY u.id DESC
        """)
        for d in cursor.fetchall():
            drivers.append({
                'id': d[0], 'name': d[1], 'email': d[2], 'phone': d[3], 'created_at': d[4],
                'license_number': d[5], 'license_expiry': d[6], 'assigned_bus': d[7], 'status': d[8],
                'bus_number': d[9], 'route': d[10]
            })
    return jsonify(drivers)

@app.route('/admin/performance')
@login_required
@role_required('admin')
def admin_performance():
    """Get driver performance data"""
    performance_data = []
    if db and cursor:
        cursor.execute("""
            SELECT u.name, dp.date, dp.trips_completed, dp.punctuality_score, 
                   dp.total_passengers, dp.sos_alerts, d.license_number, d.experience_years
            FROM driver_performance dp
            JOIN users u ON dp.conductor_id = u.id
            LEFT JOIN driver d ON u.id = d.user_id
            ORDER BY dp.date DESC LIMIT 30
        """)
        for p in cursor.fetchall():
            performance_data.append({
                'driver_name': p[0], 'date': p[1].strftime('%Y-%m-%d'),
                'trips_completed': p[2], 'punctuality_score': float(p[3]),
                'total_passengers': p[4], 'sos_alerts': p[5],
                'license_number': p[6], 'experience_years': p[7]
            })
    return jsonify(performance_data)

@app.route('/admin/sos-alerts')
@login_required
@role_required('admin')
def admin_sos_alerts():
    """Get active SOS alerts"""
    alerts = []
    if db and cursor:
        cursor.execute("""
            SELECT b.id, b.bus_number, b.route, u.name, b.updated_at
            FROM buses b
            LEFT JOIN users u ON b.conductor_id = u.id
            WHERE b.sos_active = 1
        """)
        for a in cursor.fetchall():
            alerts.append({
                'bus_id': a[0], 'bus_number': a[1], 'route': a[2],
                'driver_name': a[3], 'alert_time': a[4].strftime('%Y-%m-%d %H:%M:%S')
            })
    return jsonify(alerts)

# ---------------------- Enhanced Driver APIs ----------------------
@app.route('/driver/start-trip', methods=['POST'])
@login_required
@role_required('conductor', 'admin')
def driver_start_trip():
    """Start a new trip"""
    data = request.get_json() or {}
    bus_id = data.get('bus_id')
    route_id = data.get('route_id')
    if db and cursor and bus_id and route_id:
        cursor.execute("""
            INSERT INTO trips (bus_id, conductor_id, route_id, start_time, status)
            VALUES (%s, %s, %s, NOW(), 'In Progress')
        """, (bus_id, session.get('user_id'), route_id))
        db.commit()
        return jsonify({'success': True})
    return jsonify({'error': 'Invalid request'}), 400

@app.route('/driver/end-trip', methods=['POST'])
@login_required
@role_required('conductor', 'admin')
def driver_end_trip():
    """End current trip"""
    data = request.get_json() or {}
    trip_id = data.get('trip_id')
    passenger_count = data.get('passenger_count', 0)
    if db and cursor and trip_id:
        cursor.execute("""
            UPDATE trips SET end_time = NOW(), status = 'Completed', passenger_count = %s
            WHERE id = %s AND conductor_id = %s
        """, (passenger_count, trip_id, session.get('user_id')))
        db.commit()
        return jsonify({'success': True})
    return jsonify({'error': 'Invalid request'}), 400

@app.route('/driver/my-trips')
@login_required
@role_required('conductor', 'admin')
def driver_my_trips():
    """Get driver's trip history"""
    trips = []
    if db and cursor:
        cursor.execute("""
            SELECT t.id, t.start_time, t.end_time, t.status, t.passenger_count,
                   b.bus_number, r.route_name, d.license_number, d.experience_years
            FROM trips t
            JOIN buses b ON t.bus_id = b.id
            JOIN routes r ON t.route_id = r.id
            LEFT JOIN driver d ON t.conductor_id = d.user_id
            WHERE t.conductor_id = %s
            ORDER BY t.start_time DESC LIMIT 20
        """, (session.get('user_id'),))
        for t in cursor.fetchall():
            trips.append({
                'id': t[0], 'start_time': t[1].strftime('%Y-%m-%d %H:%M:%S') if t[1] else None,
                'end_time': t[2].strftime('%Y-%m-%d %H:%M:%S') if t[2] else None,
                'status': t[3], 'passenger_count': t[4], 'bus_number': t[5], 'route_name': t[6],
                'license_number': t[7], 'experience_years': t[8]
            })
    return jsonify(trips)

# ---------------------- Enhanced Chat System ----------------------
@app.route('/api/chat/send', methods=['POST'])
@login_required
def chat_send():
    data = request.get_json() or {}
    message = data.get('message')
    to_role = data.get('to_role')  # 'admin' or 'conductor'
    if not message:
        return jsonify({'error': 'message required'}), 400
    if db and cursor:
        cursor.execute(
            "INSERT INTO chats (from_user_id, from_role, to_role, message) VALUES (%s, %s, %s, %s)",
            (session.get('user_id') or 0, session.get('role') or 'passenger', to_role or 'admin', message)
        )
        db.commit()
        return jsonify({'success': True})
    return jsonify({'error': 'DB not available in demo'}), 503

@app.route('/api/chat/list')
@login_required
def chat_list():
    since_id = request.args.get('since_id', default=0, type=int)
    items = []
    if db and cursor:
        cursor.execute("""
            SELECT c.id, c.from_user_id, c.from_role, c.to_role, c.message, c.created_at, u.name
            FROM chats c
            LEFT JOIN users u ON c.from_user_id = u.id
            WHERE c.id > %s ORDER BY c.id ASC LIMIT 100
        """, (since_id,))
        for r in cursor.fetchall():
            items.append({
                'id': r[0], 'from_user_id': r[1], 'from_role': r[2], 'to_role': r[3], 
                'message': r[4], 'created_at': r[5].strftime('%Y-%m-%d %H:%M:%S'),
                'from_name': r[6]
            })
    return jsonify(items)

# ---------------------- Notifications System ----------------------
@app.route('/api/notifications')
@login_required
def get_notifications():
    """Get user notifications"""
    notifications = []
    user_id = session.get('user_id')
    user_role = session.get('role', 'passenger')
    
    if db and cursor:
        # Get notifications for the specific user or global notifications
        cursor.execute("""
            SELECT id, title, message, type, is_read, created_at, user_id
            FROM notifications 
            WHERE user_id = %s OR user_id IS NULL OR target_role = %s OR target_role IS NULL
            ORDER BY created_at DESC LIMIT 50
        """, (user_id, user_role))
        for n in cursor.fetchall():
            notifications.append({
                'id': n[0], 'title': n[1], 'message': n[2], 'type': n[3],
                'is_read': bool(n[4]), 'created_at': n[5].strftime('%Y-%m-%d %H:%M:%S'),
                'is_global': n[6] is None
            })
    else:
        # Mock notifications for demo
        mock_notifications = [
            {
                'id': 1, 'title': 'Welcome to Bus Tracker!', 
                'message': 'Thank you for using our real-time bus tracking system. Get live updates on bus locations and schedules.',
                'type': 'info', 'is_read': False, 'created_at': '2025-01-27 10:00:00', 'is_global': True
            },
            {
                'id': 2, 'title': 'Route 24A Delayed', 
                'message': 'Bus 24A on Marathahalli → Majestic route is running 15 minutes late due to traffic.',
                'type': 'warning', 'is_read': False, 'created_at': '2025-01-27 09:45:00', 'is_global': False
            },
            {
                'id': 3, 'title': 'New Feature: ETA Notifications', 
                'message': 'You can now enable push notifications to get alerts when your bus is approaching your stop.',
                'type': 'info', 'is_read': True, 'created_at': '2025-01-27 08:30:00', 'is_global': True
            }
        ]
        notifications = mock_notifications
    
    return jsonify(notifications)

@app.route('/api/notifications/<int:notification_id>/read', methods=['POST'])
@login_required
def mark_notification_read(notification_id):
    """Mark notification as read"""
    if db and cursor:
        cursor.execute("""
            UPDATE notifications SET is_read = 1 
            WHERE id = %s AND user_id = %s
        """, (notification_id, session.get('user_id')))
        db.commit()
    return jsonify({'success': True})

# Register Page - Main registration with role selection
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        phone = request.form.get("phone")
        # Only allow roles our app recognizes; default to passenger
        role = request.form.get("role", "passenger")
        if role not in ("passenger", "conductor", "admin"):
            role = "passenger"
        # Align role with DB enum (handles schemas that use 'driver' instead of 'conductor')
        
        # If role is conductor, redirect to the detailed driver registration page
        if role == "conductor":
            # We can pass the already entered data to the next form
            return redirect(url_for('register_driver', 
                                    name=name, 
                                    email=email, 
                                    phone=phone,
                                    # Note: Not passing password for security
                                    ))

        # Continue with passenger registration
        db_role = normalize_role_for_db(role)

        if db and cursor:
            try:
                # Hash password (simple hash for demo)
                password_hash = hashlib.md5(password.encode()).hexdigest()
                # Detect whether the current DB has a 'phone' column; some older schemas may not
                cursor.execute("SHOW COLUMNS FROM users LIKE 'phone'")
                phone_column_exists = cursor.fetchone() is not None
                if phone_column_exists:
                    cursor.execute(
                        "INSERT INTO users (name, email, phone, password, role) VALUES (%s, %s, %s, %s, %s)",
                        (name, email, phone, password_hash, db_role)
                    )
                else:
                    cursor.execute(
                        "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, %s)",
                        (name, email, password_hash, db_role)
                    )
                db.commit()
                return redirect(url_for("login"))
            except Exception as e:
                return f"Registration failed: {e}"
        else:
            # Mock registration
            return redirect(url_for("login"))
    
    return render_template("register.html")

# Admin Registration Page
@app.route("/register/admin", methods=["GET", "POST"])
def register_admin():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]
        phone = request.form.get("phone")
        employee_id = request.form.get("employee_id")
        department = request.form.get("department")
        admin_level = request.form.get("admin_level")
        notes = request.form.get("notes")
        
        # Validate passwords match
        if password != confirm_password:
            return "❌ Passwords do not match!"
        
        if db and cursor:
            try:
                # Check if email already exists
                cursor.execute("SELECT id FROM users WHERE email=%s", (email,))
                if cursor.fetchone():
                    return "❌ Email already registered!"
                
                # Hash password
                password_hash = hashlib.md5(password.encode()).hexdigest()
                
                # Dynamically build the INSERT query to avoid 'Unknown column' errors
                columns = ['name', 'email', 'phone', 'password', 'role', 'notes']
                values = [name, email, phone, password_hash, 'admin', notes]
                
                # Add optional fields if they are provided
                if employee_id:
                    columns.append('employee_id')
                    values.append(employee_id)
                if department:
                    columns.append('department')
                    values.append(department)
                if admin_level:
                    columns.append('admin_level')
                    values.append(admin_level)

                cols_str = ', '.join(columns)
                placeholders = ', '.join(['%s'] * len(values))
                query = f"INSERT INTO users ({cols_str}) VALUES ({placeholders})"

                cursor.execute(query, tuple(values))
                db.commit()
                
                return redirect(url_for("login"))
            except Exception as e:
                return f"Admin registration failed: {e}"
        else:
         # Mock admin registration
            return redirect(url_for("login"))
    
    return render_template("admin_register.html")

# Driver Registration Page
@app.route("/register/driver", methods=["GET", "POST"])
def register_driver():
    if request.method == "POST":
        # Basic user information
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]
        phone = request.form.get("phone")
        employee_id = request.form.get("employee_id")
        
        # Driver-specific information
        license_number = request.form.get("license_number")
        license_expiry = request.form.get("license_expiry")
        license_class = request.form.get("license_class")
        experience_years = request.form.get("experience_years")
        assigned_bus = request.form.get("assigned_bus")
        shift_preference = request.form.get("shift_preference")
        route_experience = request.form.get("route_experience")
        emergency_contact = request.form.get("emergency_contact")
        address = request.form.get("address")
        medical_clearance = request.form.get("medical_clearance")
        driver_notes = request.form.get("notes")
        
        # Validate passwords match
        if password != confirm_password:
            return "❌ Passwords do not match!"
        
        if db and cursor:
            try:
                # Check if email already exists
                cursor.execute("SELECT id FROM users WHERE email=%s", (email,))
                if cursor.fetchone():
                    return "❌ Email already registered!"
                
                # Hash password
                password_hash = hashlib.md5(password.encode()).hexdigest()
                
                # Ensure role value matches DB schema
                driver_role = normalize_role_for_db('conductor')

                # 1. Insert into users table
                user_columns = ['name', 'email', 'phone', 'password', 'role', 'notes']
                user_values = [name, email, phone, password_hash, driver_role, driver_notes]
                if employee_id:
                    user_columns.append('employee_id')
                    user_values.append(employee_id)
                
                user_cols_str = ', '.join(user_columns)
                user_placeholders = ', '.join(['%s'] * len(user_values))
                user_query = f"INSERT INTO users ({user_cols_str}) VALUES ({user_placeholders})"
                cursor.execute(user_query, tuple(user_values))
                
                # 2. Get the new user's ID
                user_id = cursor.lastrowid
                
                # 3. Insert into driver table
                cursor.execute("""
                    INSERT INTO driver (user_id, license_number, license_expiry, license_class,
                    experience_years, assigned_bus, shift_preference, route_experience, 
                    emergency_contact, address, medical_clearance, driver_notes, employee_id) 
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (user_id, license_number, license_expiry, license_class, experience_years,
                      assigned_bus, shift_preference, route_experience, emergency_contact,
                      address, medical_clearance, driver_notes, employee_id))
                
                db.commit()
                
                return redirect(url_for("login"))
            except Exception as e:
                return f"Driver registration failed: {e}"
        else:
            # Mock driver registration
            return redirect(url_for("login"))
    
    name = request.args.get('name', '')
    email = request.args.get('email', '')
    phone = request.args.get('phone', '')
    
    return render_template("driver_register.html", name=name, email=email, phone=phone)

# Login Page
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        if db and cursor:
            try:
                password_hash = hashlib.md5(password.encode()).hexdigest()
                cursor.execute("SELECT * FROM users WHERE email=%s AND password=%s", (email, password_hash))
                user = cursor.fetchone()

                if user:
                    session["user"] = user[1]  # store name in session
                    session["user_id"] = user[0]  # store user ID
                    # Normalize role values from legacy data: map 'driver' -> 'conductor', None -> 'passenger'
                    db_role = user[4]
                    normalized_role = (db_role or 'passenger')
                    if normalized_role == 'driver':
                        normalized_role = 'conductor'
                    session["role"] = normalized_role
                    # Optionally persist the normalized role back to DB
                    if db_role != normalized_role:
                        try:
                            cursor.execute("UPDATE users SET role=%s WHERE id=%s", (normalized_role, user[0]))
                            db.commit()
                        except Exception:
                            pass
                    
                    # Redirect based on user role
                    if normalized_role == 'admin':
                        return redirect(url_for("admin_page"))
                    elif normalized_role == 'conductor':
                        return redirect(url_for("conductor_page"))
                    else:  # passenger
                        return redirect(url_for("passenger_page"))
                else:
                    return "❌ Invalid login!"
            except Exception as e:
                return f"Login failed: {e}"
        else:
            # Mock login
            if email == "admin@example.com" and password == "admin123":
                session["user"] = "Admin User"
                session["user_id"] = 1
                session["role"] = 'admin'
                return redirect(url_for("admin_page"))
            elif email == "conductor@example.com" and password == "conductor123":
                session["user"] = "Conductor User"
                session["user_id"] = 2
                session["role"] = 'conductor'
                return redirect(url_for("conductor_page"))
            elif email == "passenger@example.com" and password == "passenger123":
                session["user"] = "Passenger User"
                session["user_id"] = 3
                session["role"] = 'passenger'
                return redirect(url_for("passenger_page"))
            else:
                return "❌ Invalid login! (Use admin@example.com/admin123, conductor@example.com/conductor123, or passenger@example.com/passenger123 for demo)"
    
    return render_template("login.html")

# Dashboard - redirect to appropriate role-specific page
@app.route("/dashboard")
@login_required
def dashboard():
    user_role = session.get("role")
    if user_role == 'admin':
        return redirect(url_for("admin_page"))
    elif user_role == 'conductor':
        return redirect(url_for("conductor_page"))
    else:  # passenger or default
        return redirect(url_for("passenger_page"))

# Logout
@app.route("/logout")
def logout():
    session.pop("user", None)
    session.pop("user_id", None)
    return redirect(url_for("home"))
# Initialize database tables if they don't exist
def init_database():
    if db and cursor:
        try:
            # Create users table (basic user information only)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(100) NOT NULL,
                    email VARCHAR(100) UNIQUE NOT NULL,
                    password VARCHAR(255) NOT NULL,
                    phone VARCHAR(20),
                    role ENUM('passenger', 'conductor', 'admin') DEFAULT 'passenger',
                    employee_id VARCHAR(50),
                    department VARCHAR(100),
                    admin_level ENUM('super_admin', 'admin', 'moderator'),
                    notes TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Create driver table (driver-specific information)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS driver (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    employee_id VARCHAR(50),
                    license_number VARCHAR(50) NOT NULL,
                    license_expiry DATE NOT NULL,
                    license_class VARCHAR(10) NOT NULL,
                    experience_years INT DEFAULT 0,
                    assigned_bus INT,
                    shift_preference VARCHAR(20),
                    route_experience VARCHAR(50),
                    emergency_contact VARCHAR(20),
                    address TEXT,
                    medical_clearance DATE,
                    driver_notes TEXT,
                    status ENUM('active', 'inactive', 'suspended') DEFAULT 'active',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (assigned_bus) REFERENCES buses(id)
                )
            """)
            
            # Create buses table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS buses (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    bus_number VARCHAR(20) NOT NULL,
                    route VARCHAR(200) NOT NULL,
                    lat DECIMAL(10, 8) NOT NULL,
                    lng DECIMAL(11, 8) NOT NULL,
                    status ENUM('On Time', 'Delayed', 'Early', 'Not Running') DEFAULT 'On Time',
                    occupancy ENUM('Low','Medium','Full') DEFAULT 'Low',
                    sos_active TINYINT(1) DEFAULT 0,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    conductor_id INT,
                    FOREIGN KEY (conductor_id) REFERENCES users(id)
                )
            """)
            
            # Create routes table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS routes (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    route_number VARCHAR(20) NOT NULL,
                    route_name VARCHAR(200) NOT NULL,
                    start_location VARCHAR(100) NOT NULL,
                    end_location VARCHAR(100) NOT NULL,
                    status ENUM('Active', 'Inactive') DEFAULT 'Active',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Create chats table (admin-driver chat)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chats (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    from_user_id INT NOT NULL,
                    from_role ENUM('admin','conductor','passenger') NOT NULL,
                    to_role ENUM('admin','conductor') NOT NULL,
                    message TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Create trips table for tracking driver performance
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS trips (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    bus_id INT NOT NULL,
                    conductor_id INT NOT NULL,
                    route_id INT NOT NULL,
                    start_time TIMESTAMP,
                    end_time TIMESTAMP,
                    status ENUM('Scheduled', 'In Progress', 'Completed', 'Cancelled') DEFAULT 'Scheduled',
                    punctuality_score INT DEFAULT 0,
                    passenger_count INT DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (bus_id) REFERENCES buses(id),
                    FOREIGN KEY (conductor_id) REFERENCES users(id),
                    FOREIGN KEY (route_id) REFERENCES routes(id)
                )
            """)
            
            # Create driver performance table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS driver_performance (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    conductor_id INT NOT NULL,
                    date DATE NOT NULL,
                    trips_completed INT DEFAULT 0,
                    punctuality_score DECIMAL(5,2) DEFAULT 0.0,
                    total_passengers INT DEFAULT 0,
                    sos_alerts INT DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (conductor_id) REFERENCES users(id)
                )
            """)
            
            # Create notifications table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS notifications (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT,
                    title VARCHAR(200) NOT NULL,
                    message TEXT NOT NULL,
                    type ENUM('info', 'warning', 'emergency') DEFAULT 'info',
                    target_role ENUM('passenger', 'conductor', 'admin'),
                    is_read TINYINT(1) DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
            """)
            
            # Create passenger_trips table for tracking passenger journeys
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS passenger_trips (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    passenger_id INT NOT NULL,
                    trip_id INT NOT NULL,
                    boarding_stop VARCHAR(200),
                    alighting_stop VARCHAR(200),
                    boarding_time TIMESTAMP,
                    alighting_time TIMESTAMP,
                    fare DECIMAL(10,2),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (passenger_id) REFERENCES users(id),
                    FOREIGN KEY (trip_id) REFERENCES trips(id)
                )
            """)
            
            db.commit()
            print("✅ Database tables initialized successfully")
            
            # Insert sample data if tables are empty
            cursor.execute("SELECT COUNT(*) FROM buses")
            if cursor.fetchone()[0] == 0:
                sample_buses = [
                    ("24A", "Marathahalli → Majestic", 12.9716, 77.5946, "On Time"),
                    ("18B", "BTM → KR Market", 12.9166, 77.6101, "Delayed"),
                    ("45D", "Silk Board → Shivajinagar", 12.8994, 77.6223, "On Time"),
                    ("12C", "Whitefield → City Center", 12.9698, 77.7500, "On Time"),
                    ("33E", "Electronic City → Majestic", 12.8456, 77.6603, "Delayed")
                ]
                cursor.executemany("""
                    INSERT INTO buses (bus_number, route, lat, lng, status) 
                    VALUES (%s, %s, %s, %s, %s)
                """, sample_buses)
                db.commit()
                print("✅ Sample bus data inserted")
                
        except Exception as e:
            print(f"❌ Database initialization failed: {e}")

if __name__ == "__main__":
    init_database()
    print("🚌 Starting Real-Time Bus Tracker Server...")
    print("📍 Map available at: http://localhost:5000/map")
    print("🔐 Admin login: admin@example.com / admin123")
    app.run(debug=True, host='0.0.0.0', port=5000)
