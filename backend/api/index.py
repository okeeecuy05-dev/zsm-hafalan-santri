import sys
import os

# Trik agar Vercel bisa menemukan folder 'app' di luar folder 'api'
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main import app
