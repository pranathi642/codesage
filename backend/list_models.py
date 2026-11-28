from app.services.answer_generator import _get_client

for m in _get_client().models.list():
    if "generateContent" in (m.supported_actions or []):
        print(m.name)