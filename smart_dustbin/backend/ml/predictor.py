"""
================================================================
 ml/predictor.py — Linear Regression Fill Level Predictor
================================================================
 Features: hour_of_day, day_of_week, current_fill, fill_rate/hr
 Target  : fill_pct at next measurement (~2h ahead)
 Fallback: linear extrapolation when no model trained yet
================================================================
"""
import numpy as np, os, pickle
from datetime import datetime, timedelta


class WastePredictor:

    MODEL_PATH = 'ml/waste_model.pkl'

    def __init__(self):
        self.model, self.trained = None, False
        if os.path.exists(self.MODEL_PATH):
            try:
                with open(self.MODEL_PATH,'rb') as f:
                    self.model = pickle.load(f)
                self.trained = True
                print('[ML] Model loaded from', self.MODEL_PATH)
            except Exception as e:
                print('[ML] Load error:', e)
        else:
            print('[ML] No saved model — using linear extrapolation')

    # ── predict ──────────────────────────────
    def predict(self, bin_id: str) -> dict:
        try:
            from models.database import BinReading, Bin
        except Exception:
            return self._empty()

        b = Bin.query.filter_by(bin_id=bin_id).first()
        threshold = b.threshold if b else 80

        recs = (BinReading.query.filter_by(bin_id=bin_id)
                .order_by(BinReading.timestamp.desc()).limit(12).all())
        if not recs:
            return self._empty()

        cur  = recs[0].fill_pct
        rate = self._rate(recs)           # % per hour
        now  = datetime.utcnow()
        X    = np.array([[now.hour, now.weekday(), cur, rate]])

        pred = float(self.model.predict(X)[0]) if self.trained \
               else cur + rate * 2
        pred = float(np.clip(pred, 0, 100))

        h2o = max(0, (threshold - cur) / rate) if rate > 0 else 999
        return {
            'current_fill':       round(cur,  1),
            'predicted_2h':       round(pred, 1),
            'fill_rate_per_hour': round(rate, 2),
            'hours_to_overflow':  round(h2o,  1) if h2o < 999 else None,
            'overflow_time':      (now + timedelta(hours=h2o)).isoformat() if h2o < 48 else None,
            'will_overflow_2h':   pred >= threshold,
            'threshold':          threshold,
            'model':              'LinearRegression' if self.trained else 'Extrapolation',
        }

    # ── train ────────────────────────────────
    def train(self):
        """Train on all BinReading rows. Returns {r2, rmse} or None."""
        try:
            from sklearn.linear_model    import LinearRegression
            from sklearn.model_selection import train_test_split
            from sklearn.metrics         import r2_score, mean_squared_error
            from models.database         import BinReading
        except ImportError:
            print('[ML] scikit-learn not installed'); return None

        recs = BinReading.query.order_by(BinReading.timestamp).all()
        if len(recs) < 20:
            print(f'[ML] Need 20+ readings, have {len(recs)}'); return None

        X, y = [], []
        for i, r in enumerate(recs[1:], 1):
            prev = recs[i-1]
            dt   = (r.timestamp - prev.timestamp).total_seconds() / 3600
            rate = (r.fill_pct - prev.fill_pct) / dt if dt > 0 else 0
            X.append([r.timestamp.hour, r.timestamp.weekday(), prev.fill_pct, rate])
            y.append(r.fill_pct)

        X, y = np.array(X), np.array(y)
        Xtr,Xte,ytr,yte = train_test_split(X, y, test_size=0.2, random_state=42)
        self.model = LinearRegression()
        self.model.fit(Xtr, ytr)
        self.trained = True

        ypred = self.model.predict(Xte)
        r2   = r2_score(yte, ypred)
        rmse = float(np.sqrt(mean_squared_error(yte, ypred)))
        print(f'[ML] Trained | R²={r2:.3f} | RMSE={rmse:.2f}%')

        os.makedirs('ml', exist_ok=True)
        with open(self.MODEL_PATH,'wb') as f:
            pickle.dump(self.model, f)
        return {'r2': round(r2,3), 'rmse': round(rmse,2)}

    # ── helpers ──────────────────────────────
    def _rate(self, recs):
        rates = []
        for i in range(min(5, len(recs)-1)):
            dt = (recs[i].timestamp - recs[i+1].timestamp).total_seconds()/3600
            if dt > 0:
                rates.append((recs[i].fill_pct - recs[i+1].fill_pct)/dt)
        return max(0, sum(rates)/len(rates)) if rates else 0.5

    def _empty(self):
        return {'current_fill':None,'predicted_2h':None,'fill_rate_per_hour':None,
                'hours_to_overflow':None,'overflow_time':None,
                'will_overflow_2h':False,'threshold':80,'model':'None'}
