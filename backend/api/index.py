import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI
from app.main import app as zsm_app

app = FastAPI()
app.mount("/api/index", zsm_app)
app.mount("/", zsm_app)