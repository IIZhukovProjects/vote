from pydantic import SecretStr
from generated.settings import Settings as GeneratedSettings

class Settings(GeneratedSettings):
    vote_origin: str = 'http://localhost:5173'
    vote_signing_secret: SecretStr
