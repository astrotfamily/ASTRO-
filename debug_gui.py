import sys, traceback
print("1. Start", sys.version, flush=True)
import tkinter as tk
r = tk.Tk()
print("2. Tk:", r.tk.call("info", "patchlevel"), flush=True)
r.destroy()
import customtkinter as ctk
print("3. CTk:", getattr(ctk, "__version__", "?"), flush=True)
try:
    app = ctk.CTk()
    app.title("DEBUG GUI")
    app.geometry("400x300+200+200")
    app.deiconify()
    app.lift()
    app.attributes("-topmost", True)
    ctk.CTkLabel(app, text="GUI OK").pack(padx=40, pady=40)
    print("4. Created, mainloop 10s...", flush=True)
    app.after(10000, app.destroy)
    app.mainloop()
    print("5. Done", flush=True)
except Exception as e:
    print("ERROR:", repr(e), flush=True)
    traceback.print_exc()
