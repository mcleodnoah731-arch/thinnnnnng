from flask import Flask, send_from_directory, request, send_file, jsonify
from flask_socketio import SocketIO
import pyautogui
import mss
from PIL import Image
import io
import base64
import time
import os

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

pyautogui.FAILSAFE = False

PIN_CODE = "040713"
authenticated_clients = set()

UPLOAD_FOLDER = r"C:\remote-control\uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Default quality mode: Sharp
quality = 92
target_width = 1920
frame_delay = 0.08

screen_w, screen_h = pyautogui.size()


@app.route("/")
def index():
    return send_from_directory(".", "index.html")


@app.route("/check-pin", methods=["POST"])
def check_pin():
    data = request.get_json(force=True)
    pin = str(data.get("pin", ""))
    return jsonify({"success": pin == PIN_CODE})


@app.route("/upload", methods=["POST"])
def upload():
    pin = request.form.get("pin")
    if pin != PIN_CODE:
        return "Forbidden", 403

    file = request.files.get("file")
    if not file:
        return "No file", 400

    path = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(path)
    return "Uploaded"


@app.route("/download/<path:filename>")
def download(filename):
    pin = request.args.get("pin")
    if pin != PIN_CODE:
        return "Forbidden", 403

    path = os.path.join(UPLOAD_FOLDER, filename)
    if not os.path.exists(path):
        return "Not found", 404

    return send_file(path, as_attachment=True)


@app.route("/files")
def files():
    pin = request.args.get("pin")
    if pin != PIN_CODE:
        return jsonify({"files": []}), 403

    return jsonify({"files": os.listdir(UPLOAD_FOLDER)})


@socketio.on("connect")
def on_connect():
    print("Browser connected")


@socketio.on("disconnect")
def on_disconnect():
    authenticated_clients.discard(request.sid)
    print("Browser disconnected")


@socketio.on("auth")
def auth(data):
    pin = str(data.get("pin", ""))
    if pin == PIN_CODE:
        authenticated_clients.add(request.sid)
        print("Client authenticated")
        return {"success": True}

    print("Wrong PIN")
    return {"success": False}


def is_auth():
    return request.sid in authenticated_clients


@socketio.on("quality")
def set_quality(data):
    global quality, target_width, frame_delay

    if not is_auth():
        return

    preset = data.get("preset", "sharp")

    if preset == "smooth":
        quality = 75
        target_width = 1280
        frame_delay = 0.04

    elif preset == "balanced":
        quality = 85
        target_width = 1600
        frame_delay = 0.06

    elif preset == "sharp":
        quality = 92
        target_width = 1920
        frame_delay = 0.08

    elif preset == "ultra":
        quality = 96
        target_width = 2560
        frame_delay = 0.10

    print(f"Quality preset changed to {preset}: quality={quality}, width={target_width}, delay={frame_delay}")


@socketio.on("tap")
def tap(data):
    if not is_auth():
        return

    pyautogui.click(
        int(data["x"] * screen_w),
        int(data["y"] * screen_h),
        button="left"
    )


@socketio.on("double_tap")
def double_tap(data):
    if not is_auth():
        return

    pyautogui.doubleClick(
        int(data["x"] * screen_w),
        int(data["y"] * screen_h),
        button="left"
    )


@socketio.on("right_click")
def right_click(data):
    if not is_auth():
        return

    pyautogui.click(
        int(data["x"] * screen_w),
        int(data["y"] * screen_h),
        button="right"
    )


@socketio.on("drag")
def drag(data):
    if not is_auth():
        return

    pyautogui.dragTo(
        int(data["x"] * screen_w),
        int(data["y"] * screen_h),
        duration=0.01,
        button="left"
    )


@socketio.on("mouse_down")
def mouse_down(data):
    if not is_auth():
        return

    pyautogui.mouseDown(button="left")


@socketio.on("mouse_up")
def mouse_up(data):
    if not is_auth():
        return

    pyautogui.mouseUp(button="left")


@socketio.on("scroll")
def scroll(data):
    if not is_auth():
        return

    pyautogui.scroll(int(data["amount"]))


@socketio.on("type_text")
def type_text(data):
    if not is_auth():
        return

    pyautogui.write(data.get("text", ""), interval=0.01)


@socketio.on("key")
def key(data):
    if not is_auth():
        return

    key_name = data.get("key")
    if key_name:
        pyautogui.press(key_name)


@socketio.on("arrow")
def arrow(data):
    if not is_auth():
        return

    direction = data.get("direction")
    if direction in ["up", "down", "left", "right"]:
        pyautogui.press(direction)


def stream_screen():
    global quality, target_width, frame_delay

    with mss.MSS() as sct:
        monitor = sct.monitors[1]

        while True:
            img = sct.grab(monitor)
            image = Image.frombytes("RGB", img.size, img.rgb)

            ratio = target_width / image.width
            target_height = int(image.height * ratio)

            image = image.resize(
                (target_width, target_height),
                Image.Resampling.LANCZOS
            )

            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=quality, optimize=True)

            encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
            socketio.emit("screen", encoded)

            time.sleep(frame_delay)


if __name__ == "__main__":
    print("Remote control server running...")
    print("http://localhost:5000")
    print("PIN: 040713")
    print("Default quality: Sharp")

    socketio.start_background_task(stream_screen)

    socketio.run(
        app,
        host="0.0.0.0",
        port=5000,
        allow_unsafe_werkzeug=True
    )