from typing import Dict, Any, Optional

class CertificateClassifier:
    _instance = None

    @classmethod
    def get_instance(cls, model_path: str, thresholds: Optional[Dict[str, float]] = None):
        if cls._instance is None:
            cls._instance = cls(model_path, thresholds=thresholds)
        elif thresholds is not None:
            cls._instance.thresholds = thresholds
        return cls._instance

    def __init__(self, model_path: str = "", thresholds: Optional[Dict[str, float]] = None):
        self.model_path = model_path
        self.thresholds = thresholds or {"genuine": 0.75, "suspicious": 0.45}
        self.model = None
        self.metadata = {}

    def classify(self, features: Dict[str, Any]) -> Dict[str, Any]:
        confidence = self._fallback_score(features)
        reasons = list(features.get("flags", []))

        # Only signals that are direct evidence of editing may override the
        # score. Substrate-noise variation was previously in this list, but it
        # was measured to fire identically on genuine and spliced documents
        # (see ImageAnalyzer._noise_inconsistency), which meant every single
        # submission was forced to FAKE. Advisory flags now contribute through
        # the score instead of short-circuiting it.
        has_critical_visual_edit = any(
            (('ELA' in r) or ('copy-move' in r) or ('software' in r))
            and 'advisory only' not in r
            for r in reasons
        )
        has_future_date = any('Future date' in r for r in reasons)

        if has_critical_visual_edit:
            # Force FAKE if there's clear visual manipulation
            confidence = min(confidence, 0.3)
            status = "FAKE"
        elif has_future_date:
            # Force SUSPICIOUS if it has a future date
            confidence = min(confidence, 0.44)
            status = "SUSPICIOUS"
        else:
            if confidence >= self.thresholds["genuine"]:
                status = "GENUINE"
            elif confidence >= self.thresholds["suspicious"]:
                status = "SUSPICIOUS"
            else:
                status = "FAKE"

        if not reasons:
            reasons = ["No significant issues detected"]

        reasons.append("Rule-based result: ML model loading is disabled")

        return {
            "status": status,
            "confidence": confidence,
            "reasons": reasons,
            "model_version": "rules-only",
            "features_used": features
        }

    def predict(self, text_features: Dict[str, Any], image_features: Dict[str, Any]) -> Dict[str, Any]:
        """Backward-compatible prediction API used by older tests and callers."""
        combined = {
            **text_features,
            **image_features,
            "flags": [
                *text_features.get("flags", []),
                *image_features.get("flags", []),
            ],
        }
        return self.classify(combined)

    def _fallback_score(self, features: Dict[str, Any]) -> float:
        text_score = float(features.get("text_authenticity_score", 0.5))
        image_score = float(features.get("image_authenticity_score", 0.5))
        return round(0.5 * text_score + 0.5 * image_score, 2)
