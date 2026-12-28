
import requests
import os
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("API_TOKEN", "").strip()

url = f"https://api.telegram.org/bot{TOKEN}/getMe"

try:
    response = requests.get(url, timeout=15)

    print("Status HTTP:", response.status_code)
    print("Respons Telegram:", response.text)

except requests.exceptions.RequestException as e:
    print("Error koneksi:", e)
