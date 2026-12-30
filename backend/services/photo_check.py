import base64
import json

from google import genai


def is_relevant(photo, complaint):
    """True or False, or None if the check fails."""
    try:
        data = base64.b64encode(photo.read()).decode()
        prompt = (
            "Does this photo clearly show the civic problem in this "
            f"complaint? Complaint: {complaint}. "
            'Reply only with JSON: {"relevant": true} or {"relevant": false}'
        )
        reply = genai.Client().interactions.create(
            model="gemini-3.6-flash",
            input=[
                {"type": "text", "text": prompt},
                {"type": "image", "data": data, "mime_type": photo.mimetype},
            ],
        )
        text = reply.output_text
        result = json.loads(text[text.index("{"):text.rindex("}") + 1])
        return result.get("relevant")
    except Exception as e:
        print("Photo check failed:", e, flush=True)
        return None
    finally:
        photo.seek(0)  # so the photo can still be saved