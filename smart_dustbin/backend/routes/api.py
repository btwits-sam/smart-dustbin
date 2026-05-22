"""
================================================================
 routes/api.py — All REST API endpoints
================================================================
"""
from flask import Blueprint, request, jsonify, current_app
from datetime import datetime, timedelta
from models.database import db, Bin, BinReading, Alert, CollectionLog

api_bp = Blueprint('api', __name__)


# ── POST /api/bin/update  (IoT sensor data) ──
@api_bp.route('/bin/update', methods=['POST'])
def update_bin():
    d = request.get_json(silent=True) or {}
    bin_id, fill = d.get('bin_id'), d.get('fill_pct')
    if not bin_id or fill is None:
        return jsonify({'error': 'bin_id and fill_pct required'}), 422

    b = Bin.query.filter_by(bin_id=bin_id).first()
    if not b:
        b = Bin(bin_id=bin_id, location=d.get('location','Auto'),
                lat=d.get('lat',0.0), lon=d.get('lon',0.0))
        db.session.add(b)

    r = BinReading(bin_id=bin_id, fill_pct=float(fill),
                   distance_cm=float(d['distance_cm']) if d.get('distance_cm') else None)
    db.session.add(r)

    # Alert if above threshold
    alert_flag = False
    if float(fill) >= b.threshold:
        if not Alert.query.filter_by(bin_id=bin_id, resolved=False).first():
            db.session.add(Alert(bin_id=bin_id, fill_pct=float(fill),
                message=f'Bin {bin_id} is {fill}% full — collect immediately.'))
            alert_flag = True

    db.session.commit()

    pred = current_app.predictor.predict(bin_id)
    current_app.sio.emit('bin_update', {
        'bin_id': bin_id, 'fill_pct': fill,
        'timestamp': r.timestamp.isoformat(),
        'alert': alert_flag, 'predicted': pred
    })
    return jsonify({'status':'ok','bin_id':bin_id,'alert':alert_flag,'predicted':pred}), 200


# ── GET /api/bins ─────────────────────────────
@api_bp.route('/bins')
def get_bins():
    bins = Bin.query.filter_by(is_active=True).all()
    return jsonify({'count': len(bins), 'bins': [b.to_dict() for b in bins]}), 200


# ── GET /api/bin/<id> ─────────────────────────
@api_bp.route('/bin/<bin_id>')
def get_bin(bin_id):
    b = Bin.query.filter_by(bin_id=bin_id).first_or_404()
    data = b.to_dict()
    since = datetime.utcnow() - timedelta(hours=24)
    data['readings_24h'] = [r.to_dict() for r in
        BinReading.query.filter(BinReading.bin_id==bin_id,
        BinReading.timestamp>=since).order_by(BinReading.timestamp).all()]
    data['prediction'] = current_app.predictor.predict(bin_id)
    return jsonify(data), 200


# ── GET /api/bin/<id>/history ─────────────────
@api_bp.route('/bin/<bin_id>/history')
def get_history(bin_id):
    days  = int(request.args.get('days', 7))
    since = datetime.utcnow() - timedelta(days=days)
    rows  = (BinReading.query
             .filter(BinReading.bin_id==bin_id, BinReading.timestamp>=since)
             .order_by(BinReading.timestamp).all())
    return jsonify({'bin_id':bin_id,'days':days,'count':len(rows),
                    'readings':[r.to_dict() for r in rows]}), 200


# ── GET /api/route ────────────────────────────
@api_bp.route('/route')
def get_route():
    threshold = int(request.args.get('threshold', 80))
    priority = []
    for b in Bin.query.filter_by(is_active=True).all():
        r = b.latest_reading()
        if r and r.fill_pct >= threshold:
            priority.append({'bin_id':b.bin_id,'location':b.location,
                             'lat':b.lat,'lon':b.lon,'fill_pct':r.fill_pct})
    if not priority:
        return jsonify({'message':'No bins above threshold','route':[],'threshold':threshold}), 200

    result = current_app.optimizer.optimize(priority)
    return jsonify({'threshold':threshold,'total_bins':len(priority),
                    'distance_km':result['distance_km'],'route':result['route'],
                    'steps':result['steps'],'algorithm':"Dijkstra's Shortest Path"}), 200


# ── GET /api/alerts ───────────────────────────
@api_bp.route('/alerts')
def get_alerts():
    resolved = request.args.get('resolved','false').lower()=='true'
    rows = Alert.query.filter_by(resolved=resolved).order_by(Alert.created_at.desc()).limit(50).all()
    return jsonify({'count':len(rows),'alerts':[a.to_dict() for a in rows]}), 200


# ── POST /api/alert/<id>/resolve ──────────────
@api_bp.route('/alert/<int:aid>/resolve', methods=['POST'])
def resolve_alert(aid):
    a = Alert.query.get_or_404(aid)
    a.resolved = True
    db.session.commit()
    return jsonify({'status':'resolved','id':aid}), 200


# ── GET /api/stats ────────────────────────────
@api_bp.route('/stats')
def get_stats():
    bins = Bin.query.filter_by(is_active=True).all()
    fills, critical = [], 0
    for b in bins:
        r = b.latest_reading()
        if r:
            fills.append(r.fill_pct)
            if r.fill_pct >= b.threshold: critical += 1
    today = datetime.utcnow().replace(hour=0,minute=0,second=0,microsecond=0)
    return jsonify({
        'total_bins':        len(bins),
        'critical_bins':     critical,
        'active_alerts':     Alert.query.filter_by(resolved=False).count(),
        'avg_fill_pct':      round(sum(fills)/len(fills),1) if fills else 0,
        'total_readings':    BinReading.query.count(),
        'collections_today': CollectionLog.query.filter(CollectionLog.collected_at>=today).count(),
    }), 200


# ── GET /api/predict/<id> ─────────────────────
@api_bp.route('/predict/<bin_id>')
def predict(bin_id):
    return jsonify({'bin_id':bin_id,'prediction':current_app.predictor.predict(bin_id)}), 200


# ── POST /api/simulate ────────────────────────
@api_bp.route('/simulate', methods=['POST'])
def simulate():
    import random
    bins, results = Bin.query.filter_by(is_active=True).all(), []
    for b in bins:
        r = b.latest_reading()
        cur = r.fill_pct if r else 20
        new_fill = min(100, cur + random.randint(3, 12))
        db.session.add(BinReading(bin_id=b.bin_id, fill_pct=new_fill,
            distance_cm=round(b.height_cm*(1-new_fill/100),1)))
        if new_fill >= b.threshold and not Alert.query.filter_by(bin_id=b.bin_id, resolved=False).first():
            db.session.add(Alert(bin_id=b.bin_id, fill_pct=new_fill,
                message=f'[SIM] {b.bin_id} at {new_fill}%'))
        results.append({'bin_id': b.bin_id, 'fill_pct': new_fill})
    db.session.commit()
    current_app.sio.emit('simulation_update', {'bins': results})
    return jsonify({'simulated': results}), 200


# ── POST /api/collect ─────────────────────────
@api_bp.route('/collect', methods=['POST'])
def log_collection():
    """Mark bins as collected — resets fill to 0."""
    d = request.get_json(silent=True) or {}
    bin_ids = d.get('bin_ids', [])
    for bid in bin_ids:
        b = Bin.query.filter_by(bin_id=bid).first()
        if b:
            db.session.add(BinReading(bin_id=bid, fill_pct=0,
                distance_cm=b.height_cm))
            Alert.query.filter_by(bin_id=bid, resolved=False).update({'resolved': True})
    db.session.add(CollectionLog(
        route_id=d.get('route_id','manual'),
        bins_json=str(bin_ids),
        distance_km=d.get('distance_km',0),
        driver=d.get('driver','Unknown')
    ))
    db.session.commit()
    return jsonify({'status':'collected','bins':bin_ids}), 200
