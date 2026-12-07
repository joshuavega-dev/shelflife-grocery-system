from urllib.parse import urlencode
import requests


class ApiError(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ApiClient:
    def __init__(self, base_url="http://127.0.0.1:8000/api"):
        self.base_url = base_url.rstrip("/")
        self.token = None
        self.user = None

    def _headers(self):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Token {self.token}"
        return headers

    def _request(self, method, path, params=None, data=None):
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            clean_params = {k: v for k, v in params.items() if v not in (None, "")}
            if clean_params:
                url = f"{url}?{urlencode(clean_params)}"

        try:
            resp = requests.request(method, url, headers=self._headers(), json=data, timeout=15)
        except requests.RequestException as exc:
            raise ApiError(f"Cannot connect to server: {exc}") from exc

        if resp.status_code == 204:
            return None

        try:
            payload = resp.json()
        except ValueError:
            payload = resp.text

        if not resp.ok:
            if isinstance(payload, dict):
                detail = payload.get("detail") or str(payload)
            else:
                detail = str(payload)
            raise ApiError(detail, status_code=resp.status_code)

        return payload

    def login(self, username, password):
        res = self._request("POST", "auth/login/", data={"username": username, "password": password})
        self.token = res.get("token")
        self.user = res.get("user")
        return self.user

    def logout(self):
        try:
            if self.token:
                self._request("POST", "auth/logout/")
        except ApiError:
            pass
        self.token = None
        self.user = None

    def get_summary(self):
        return self._request("GET", "batches/summary/")

    def list_products(self, search="", status=""):
        return self._request("GET", "products/", params={"search": search, "status": status})

    def adjust_stock(self, product_id, direction, qty, reason="", notes=""):
        return self._request(
            "POST",
            f"products/{product_id}/adjust/",
            data={
                "direction": direction,
                "qty": qty,
                "reason": reason,
                "notes": notes,
            },
        )

    def list_batches(self, search="", status="", exp_filter="all", sort="nearest_expiry"):
        return self._request(
            "GET",
            "batches/",
            params={
                "search": search,
                "status": status,
                "filter": exp_filter,
                "sort": sort,
            },
        )

    def list_disposals(self):
        return self._request("GET", "batches/disposals/")

    def list_stock_requests(self, status=""):
        return self._request("GET", "stock-requests/", params={"status": status})

    def approve_stock_request(self, req_id):
        return self._request("POST", f"stock-requests/{req_id}/approve/")

    def reject_stock_request(self, req_id):
        return self._request("POST", f"stock-requests/{req_id}/reject/")

    def list_sales(self):
        return self._request("GET", "sales/")

    def list_users(self):
        return self._request("GET", "users/")

    def create_user(self, username, password, role, email=""):
        return self._request(
            "POST",
            "users/",
            data={
                "username": username,
                "password": password,
                "role": role,
                "email": email,
            },
        )

    def toggle_user_active(self, user_id):
        return self._request("POST", f"users/{user_id}/toggle-active/")

    def delete_user(self, user_id):
        return self._request("DELETE", f"users/{user_id}/")