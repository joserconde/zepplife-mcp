import base64
import datetime
import json
import urllib.parse
import uuid
import secrets
from typing import Any, Optional, Dict, List
import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

# ZEPP Encryption Constants
ZEPP_KEY = b"xeNtBVqzDc6tuNTh"
ZEPP_IV = b"MAAAYAAAAAAAAABg"
ZEPP_CHANNEL = "a100900101016"

# Endpoints
ZEPP_TOKENS_URL = "https://api-user-us2.zepp.com/v2/registrations/tokens"
ZEPP_LOGIN_URL = "https://api-mifit-us2.zepp.com/v2/client/login"
ZEPP_LOGOUT_URL = "https://api-mifit-us2.zepp.com/v1/client/logout"


def zepp_encrypt_payload(data: bytes, key: bytes = ZEPP_KEY, iv: bytes = ZEPP_IV) -> bytes:
    cipher = AES.new(key, AES.MODE_CBC, iv=iv)
    return cipher.encrypt(pad(data, AES.block_size))


class ZeppSession:
    def __init__(
        self,
        email: Optional[str] = None,
        password: Optional[str] = None,
        app_token: Optional[str] = None,
        user_id: Optional[str] = None,
        base_url: str = "https://api-mifit.zepp.com"
    ):
        self.email = email
        self.password = password
        self.app_token = app_token
        self.user_id = user_id
        self.base_url = base_url.rstrip("/")
        self.login_token = None

    def login(self) -> Dict[str, str]:
        """Log in to Zepp server to fetch app_token and user_id, or use pre-configured tokens."""
        if self.app_token and self.user_id:
            return {"app_token": self.app_token, "user_id": self.user_id}

        if not self.email or not self.password:
            raise ValueError("Must provide email/password or app_token/user_id")

        # 1. Get access and refresh tokens
        payload = {
            "emailOrPhone": self.email,
            "state": "REDIRECTION",
            "client_id": "HuaMi",
            "password": self.password,
            "redirect_uri": "https://s3-us-west-2.amazonaws.com/hm-registration/successsignin.html",
            "region": "us-west-2",
            "token": ["access", "refresh"],
            "country_code": "US",
        }
        encoded_payload = urllib.parse.urlencode(payload, doseq=True).encode()
        encrypted_payload = zepp_encrypt_payload(encoded_payload)

        headers = {
            "app_name": "com.huami.midong",
            "appname": "com.huami.midong",
            "cv": "151689_9.12.5",
            "v": "2.0",
            "appplatform": "android_phone",
            "vb": "202509151347",
            "vn": "9.12.5",
            "user-agent": "Zepp/9.12.5 (Pixel 4; Android 12; Density/2.75)",
            "x-hm-ekv": "1",
            "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
        }

        response = requests.post(
            ZEPP_TOKENS_URL,
            data=encrypted_payload,
            headers=headers,
            allow_redirects=False
        )

        if response.status_code != 303:
            raise Exception(f"Login token request failed: {response.status_code} - {response.text}")

        location = response.headers.get("Location")
        if not location:
            raise Exception("No redirect location in tokens response")

        parsed_url = urllib.parse.urlparse(location)
        query_params = urllib.parse.parse_qs(parsed_url.query)
        access_token = query_params.get("access", [None])[0]

        if not access_token:
            raise Exception("Access token not found in redirection URL")

        # 2. Login to get app_token and user_id
        login_payload = {
            "code": access_token,
            "device_id": str(uuid.uuid4()),
            "device_model": "android_phone",
            "app_version": "9.12.5",
            "dn": "api-mifit.zepp.com,api-user.zepp.com,api-mifit.zepp.com,api-watch.zepp.com,app-analytics.zepp.com,auth.zepp.com,api-analytics.zepp.com",
            "third_name": "huami",
            "source": "com.huami.watch.hmwatchmanager:9.12.5:151689",
            "app_name": "com.huami.midong",
            "country_code": "US",
            "grant_type": "access_token",
            "allow_registration": "false",
            "lang": "en",
            "countryState": "US-NY",
        }

        login_headers = {
            "app_name": "com.huami.webapp",
            "appname": "com.huami.webapp",
            "origin": "https://user.zepp.com",
            "referer": "https://user.zepp.com/",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
        }

        login_response = requests.post(
            ZEPP_LOGIN_URL,
            data=login_payload,
            headers=login_headers
        )
        login_response.raise_for_status()
        data = login_response.json()

        token_info = data.get("token_info", {})
        self.app_token = token_info.get("app_token")
        self.user_id = token_info.get("user_id")
        self.login_token = token_info.get("login_token")

        if not self.app_token or not self.user_id:
            raise Exception("Failed to obtain app_token or user_id from login response")

        return {"app_token": self.app_token, "user_id": self.user_id}


class ZeppClient:
    def __init__(self, session: ZeppSession):
        self.session = session

    def _get_headers(self) -> Dict[str, str]:
        return {
            "apptoken": self.session.app_token,
            "appname": "com.huami.midong",
            "appplatform": "android_phone",
            "vn": "9.12.5",
            "v": "2.0",
            "user-agent": "Zepp/9.12.5 (Pixel 4; Android 12; Density/2.75)",
        }

    def get_devices(self) -> List[Dict[str, Any]]:
        """Get list of connected/paired devices."""
        url = f"{self.session.base_url}/users/{self.session.user_id}/devices"
        params = {
            "userid": self.session.user_id,
            "appid": str(secrets.randbits(64)),
            "channel": ZEPP_CHANNEL,
            "country": "US",
            "cv": "151689_9.12.5",
            "device": "android_32",
            "device_type": "android_phone",
            "enableMultiDevice": "true",
            "lang": "en_US",
            "v": "2.0",
        }
        headers = self._get_headers()
        headers["x-request-id"] = str(uuid.uuid4())

        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()
        
        return response.json().get("items", [])


    def get_weight(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Fetch weight records for a given date range and map them exactly as requested."""
        try:
            start_dt = datetime.datetime.strptime(start_date, "%Y-%m-%d")
            end_dt = datetime.datetime.strptime(end_date, "%Y-%m-%d") + datetime.timedelta(days=1) - datetime.timedelta(seconds=1)
        except Exception as e:
            raise ValueError(f"Invalid date format (should be YYYY-MM-DD): {e}")

        from_ts = int(start_dt.timestamp())
        to_ts = int(end_dt.timestamp())

        url = f"{self.session.base_url}/users/{self.session.user_id}/members/-1/weightRecords"
        params = {
            "fromTime": str(from_ts),
            "toTime": str(to_ts),
            "limit": 300,
            "isForward": 0,
            "r": str(uuid.uuid4()).upper()
        }
        headers = self._get_headers()

        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()
        
        data = response.json()
        raw_records = data.get("items") or []
        
        records = []
        for record in raw_records:
            if not isinstance(record, dict):
                continue
            
            timestamp = record.get("generatedTime") or record.get("createTime")
            time_str = ""
            if timestamp:
                try:
                    dt = datetime.datetime.fromtimestamp(float(timestamp), tz=datetime.timezone.utc)
                    time_str = dt.strftime("%Y-%m-%d %H:%M:%S+0000")
                except Exception:
                    pass
            
            summary = record.get("summary") or {}
            
            records.append({
                "time": time_str,
                "weight": summary.get("weight"),
                "height": summary.get("height"),
                "bmi": summary.get("bmi"),
                "fatRate": summary.get("fatRate"),
                "bodyWaterRate": summary.get("bodyWaterRate"),
                "boneMass": summary.get("boneMass"),
                "metabolism": summary.get("metabolism"),
                "muscleRate": summary.get("muscleRate"),
                "visceralFat": summary.get("visceralFat"),
                "rawdata": record
            })
            
        return records








