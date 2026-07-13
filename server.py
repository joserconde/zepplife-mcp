import os
import datetime
from typing import Optional, List, Dict, Any
from fastmcp import FastMCP
from dotenv import load_dotenv

# Load local .env if present
load_dotenv()

from zepp_api import ZeppSession, ZeppClient

# Initialize FastMCP Server with system instructions for the LLM
mcp = FastMCP(
    "Zepp Life MCP Server",
    instructions=(
        "Este servidor MCP proporciona acceso a los datos de la cuenta de Zepp Life (anteriormente Mi Fit) de Xiaomi / Huami.\n"
        "Es válido para:\n"
        "- Obtener información de dispositivos vinculados (smart bands, relojes, básculas inteligentes) y sus claves Bluetooth (auth_key) con 'get_devices'.\n"
        "- Consultar el historial de peso y composición corporal detallada (peso, IMC, porcentaje de grasa, masa muscular, agua, masa ósea, etc.) directo de la báscula inteligente con 'get_weight'.\n"
        "Usa las herramientas de este servidor cuando el usuario pida consultar sus dispositivos registrados de Xiaomi/Amazfit, "
        "o quiera analizar sus registros de peso y métricas de composición corporal."
    )
)


_session: Optional[ZeppSession] = None


def get_zepp_client() -> ZeppClient:
    """Lazy initialize and return the Zepp client."""
    global _session
    if _session is None:
        email = os.getenv("ZEPP_EMAIL")
        password = os.getenv("ZEPP_PASSWORD")
        app_token = os.getenv("ZEPP_APP_TOKEN")
        user_id = os.getenv("ZEPP_USER_ID")
        base_url = os.getenv("ZEPP_BASE_URL", "https://api-mifit.zepp.com")

        if not (app_token and user_id) and not (email and password):
            raise ValueError(
                "Zepp credentials not configured. Please set environment variables:\n"
                "Option A: ZEPP_APP_TOKEN and ZEPP_USER_ID (Recommended, bypasses login)\n"
                "Option B: ZEPP_EMAIL and ZEPP_PASSWORD"
            )

        session = ZeppSession(
            email=email,
            password=password,
            app_token=app_token,
            user_id=user_id,
            base_url=base_url
        )
        session.login()
        _session = session

    return ZeppClient(_session)


def get_date_range(date: Optional[str] = None, end_date: Optional[str] = None) -> tuple[str, str]:
    """Helper to default date values to today's date in YYYY-MM-DD format."""
    if not date:
        date = datetime.date.today().isoformat()
    if not end_date:
        end_date = date
    return date, end_date


@mcp.tool()
def get_devices() -> List[Dict[str, Any]]:
    """Retrieve details of paired/connected Xiaomi/Zepp wearable devices.

    Returns the MAC address, active status, device type, firmware version,
    and the Bluetooth authentication key (auth_key) if available.
    """
    client = get_zepp_client()
    return client.get_devices()




@mcp.tool()
def get_weight(date: Optional[str] = None, end_date: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieve body weight and composition records from the scale.

    Returns a list of weight records mapped to specific keys (weight, height, bmi,
    fatRate, bodyWaterRate, boneMass, metabolism, muscleRate, visceralFat, rawdata)
    with the generatedTime timestamp formatted in UTC text format.
    If start date is not specified, defaults to today. Date format must be YYYY-MM-DD.
    """
    client = get_zepp_client()
    start_d, end_d = get_date_range(date, end_date)
    return client.get_weight(start_d, end_d)




if __name__ == "__main__":
    mcp.run()

