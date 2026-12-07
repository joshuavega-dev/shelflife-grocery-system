import tkinter as tk
from tkinter import messagebox

from admin_view import AdminView
from api_client import ApiClient, ApiError
from login_view import LoginView
from theme import setup_style


class BerdeMartAdminApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("BerdeMart — Admin Desktop Terminal")
        self.geometry("1120x680")
        self.minsize(960, 580)
        setup_style(self)

        self.api = ApiClient()
        self.current_view = None
        self.show_login()

    def _set_view(self, view_cls):
        if self.current_view is not None:
            self.current_view.destroy()
        self.current_view = view_cls(self, self)
        self.current_view.pack(fill="both", expand=True)

    def show_login(self):
        self._set_view(LoginView)

    def on_logged_in(self):
        self._set_view(AdminView)

    def logout(self):
        self.api.logout()
        self.show_login()

    def handle_error(self, exc: ApiError, title="Error", parent=None):
        messagebox.showerror(title, str(exc), parent=parent or self)
        if exc.status == 401:
            self.show_login()


if __name__ == "__main__":
    app = BerdeMartAdminApp()
    app.mainloop()