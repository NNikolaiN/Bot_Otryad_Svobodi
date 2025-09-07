from pydantic_settings import BaseSettings # type: ignore
from typing import List

class Settings(BaseSettings):
    token: str
    admins: List[int]

    class Config:
        env_file = "token.env"
        env_file_encoding = "utf-8"

settings = Settings()

TOKEN = settings.token
ADMINS = settings.admins
