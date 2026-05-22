"""
================================================================
 models/database.py — SQLAlchemy Models + DB Init
================================================================
 Tables: bins | bin_readings | alerts | collection_logs
================================================================
"""

from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import json, random

db = SQLAlchemy()


# ── Bin ──────────────────────────────────────
class Bin(db.Model):
    __tablename__ = 'bins'
    id          = db.Column(db.Integer,     primary_key=True)
    bin_id      = db.Column(db.String(20),  unique=True, nullable=False)
    location    = db.Column(db.String(120), nullable=False)
    lat         = db.Column(db.Float,       nullable=False)
    lon         = db.Column(db.Float,       nullable=False)
    height_cm   = db.Column(db.Integer,     default=50)
    threshold   = db.Column(db.Integer,     default=80)
    is_active   = db.Column(db.Boolean,     default=True)
    created_at  = db.Column(db.DateTime,    default=datetime.utcnow)
    readings    = db.relationship('BinReading', backref='bin',
                                  lazy=True, cascade='all, delete-orphan')

    def latest_reading(self):
        return (BinReading.query.filter_by(bin_id=self.bin_id)
                .order_by(BinReading.timestamp.desc()).first())

    def to_dict(self):
        r = self.latest_reading()
        fp = r.fill_pct if r else 0
        return {
            'id':        self.id,
            'bin_id':    self.bin_id,
            'location':  self.location,
            'lat':       self.lat,
            'lon':       self.lon,
            'height_cm': self.height_cm,
            'threshold': self.threshold,
            'is_active': self.is_active,
            'fill_pct':  round(fp, 1),
            'last_seen': r.timestamp.isoformat() if r else None,
            'status':    _status(fp, self.threshold),
        }


# ── BinReading ───────────────────────────────
class BinReading(db.Model):
    __tablename__ = 'bin_readings'
    id          = db.Column(db.Integer,  primary_key=True)
    bin_id      = db.Column(db.String(20),
                            db.ForeignKey('bins.bin_id'), nullable=False)
    fill_pct    = db.Column(db.Float,    nullable=False)
    distance_cm = db.Column(db.Float)
    timestamp   = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    def to_dict(self):
        return {'id': self.id, 'bin_id': self.bin_id,
                'fill_pct': self.fill_pct, 'distance_cm': self.distance_cm,
                'timestamp': self.timestamp.isoformat()}


# ── Alert ────────────────────────────────────
class Alert(db.Model):
    __tablename__ = 'alerts'
    id         = db.Column(db.Integer,   primary_key=True)
    bin_id     = db.Column(db.String(20), nullable=False)
    fill_pct   = db.Column(db.Float,     nullable=False)
    alert_type = db.Column(db.String(30), default='OVERFLOW_WARNING')
    message    = db.Column(db.Text)
    resolved   = db.Column(db.Boolean,   default=False)
    created_at = db.Column(db.DateTime,  default=datetime.utcnow)

    def to_dict(self):
        return {'id': self.id, 'bin_id': self.bin_id, 'fill_pct': self.fill_pct,
                'alert_type': self.alert_type, 'message': self.message,
                'resolved': self.resolved, 'created_at': self.created_at.isoformat()}


# ── CollectionLog ────────────────────────────
class CollectionLog(db.Model):
    __tablename__ = 'collection_logs'
    id           = db.Column(db.Integer, primary_key=True)
    route_id     = db.Column(db.String(40))
    bins_json    = db.Column(db.Text)   # JSON list of bin_ids
    distance_km  = db.Column(db.Float)
    driver       = db.Column(db.String(80))
    collected_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {'id': self.id, 'route_id': self.route_id,
                'bins': json.loads(self.bins_json or '[]'),
                'distance_km': self.distance_km, 'driver': self.driver,
                'collected_at': self.collected_at.isoformat()}


# ── Helpers ──────────────────────────────────
def _status(fill, threshold=80):
    if   fill >= threshold:       return 'CRITICAL'
    elif fill >= threshold * 0.7: return 'WARNING'
    return 'OK'


def seed_demo_data():
    """Insert 6 demo bins + initial readings if DB is empty."""
    if Bin.query.count() > 0:
        return
    demo = [
        ('BIN_001', 'Govenment Engineering college Jamui',     24.95423, 86.18289, 50),
        ('BIN_002', 'Mahisouri Chowk',    24.92641, 86.22134, 60),
        ('BIN_003', 'kachehri Chowk',      24.93016, 86.22699, 50),
        ('BIN_004', 'Jamui Railway Station ',    24.97222, 86.25526, 70),
        ('BIN_005', 'Sadar Hospital Jamui',          24.92429, 86.22402, 60),
        ('BIN_006', 'Bodhwan Talab Jamui',      24.91794, 86.22181, 50),
    ]
    for bid, loc, lat, lon, h in demo:
        b = Bin(bin_id=bid, location=loc, lat=lat, lon=lon, height_cm=h)
        db.session.add(b)
        fill = random.randint(15, 92)
        db.session.add(BinReading(
            bin_id=bid, fill_pct=fill,
            distance_cm=round(h*(1-fill/100), 1)
        ))
        if fill >= 80:
            db.session.add(Alert(
                bin_id=bid, fill_pct=fill,
                message=f'Demo: {bid} is {fill}% full — collection needed.'
            ))
    db.session.commit()
    print('[DB] Demo data seeded (6 bins)')
