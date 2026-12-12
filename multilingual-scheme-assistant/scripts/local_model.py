"""Opt-in integration check against a real local Ollama process using synthetic text."""

from scheme_assistant.language import extract
from scheme_assistant.config import load_settings
from scheme_assistant.web import service


def main() -> None:
    """Fail explicitly if the fallback was used during this integration check."""
    cfg = load_settings()
    profile, active = extract("मैं तेलंगाना का 22 साल का किसान हूँ।", cfg)
    assert active and profile.age == 22, "Expected the stated age in a valid profile"
    print("Synthetic profile age:", profile.age)
    response = service().answer("I am a farmer in Telangana. I need farmer insurance.")
    print("General question mode:", response["mode"])
    if response["matches"]:
        assert response["matches"][0]["scheme_id"] == "tg-rythu-bima"
    else:
        assert response["message"] and response["portal"]
    response = service().answer(
        "I am a farmer in Telangana. What age range is listed for Rythu Bima?"
    )
    print("Explicit question mode:", response["mode"])
    assert response["mode"] == "local-llm-planned"
    assert response["matches"][0]["scheme_id"] == "tg-rythu-bima"


if __name__ == "__main__":
    main()
