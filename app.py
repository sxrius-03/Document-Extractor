import os
import json
import uuid
import threading
import time
import multiprocessing
import queue as pyqueue
from flask import Flask, render_template, request, jsonify
from werkzeug.utils import secure_filename
from engines.parser import get_hardware_status, parse_document, CONFIG_PATH, parser_worker

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(__file__), "uploads")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB Max upload size

# Ensure upload directory exists
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

# In-memory store for processing tasks
TASKS = {}

def load_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"device": "auto"}

def save_config(config_data):
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(config_data, f, indent=2)
        return True
    except Exception:
        return False

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/select-input-files", methods=["GET"])
def select_input_files():
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    file_paths = filedialog.askopenfilenames(
        title="Select Documents",
        filetypes=[("Documents", "*.pdf *.docx *.pptx"), ("All Files", "*.*")]
    )
    root.destroy()
    return jsonify({"success": True, "paths": list(file_paths)})

@app.route("/api/select-folder", methods=["GET"])
def select_folder():
    import tkinter as tk
    from tkinter import filedialog
    # Create root window and hide it
    root = tk.Tk()
    root.withdraw()
    # Bring dialog to front
    root.attributes('-topmost', True)
    folder_path = filedialog.askdirectory()
    root.destroy()
    return jsonify({"success": True, "path": folder_path})

@app.route("/api/config", methods=["GET", "POST"])
def api_config():
    if request.method == "POST":
        data = request.json or {}
        device = data.get("device", "auto")
        if device not in ["auto", "cpu", "gpu"]:
            return jsonify({"success": False, "error": "Invalid device selection"}), 400
            
        config = {
            "device": device,
            "md_path": data.get("md_path", ""),
            "img_path": data.get("img_path", ""),
            "num_threads": int(data.get("num_threads", 4))
        }
        if save_config(config):
            return jsonify({
                "success": True,
                "config": config,
                "hardware_status": get_hardware_status(use_cache=True)  # use cached result — probing on every save is slow
            })
        return jsonify({"success": False, "error": "Failed to write config file"}), 500
        
    # GET request — always probe fresh
    config = load_config()
    hw_status = get_hardware_status()
    return jsonify({
        "success": True,
        "config": config,
        "hardware_status": hw_status
    })

def async_parse_task(task_id, file_path):
    filename = os.path.basename(file_path)
    TASKS[task_id] = {
        "status": "processing",
        "progress": 15,
        "message": "Uploading and caching document...",
        "result": None,
        "cancel_requested": False,
        "logs": [f"[{time.strftime('%H:%M:%S')}] Started task {task_id} for file {filename}",
                 f"[{time.strftime('%H:%M:%S')}] Uploading and caching document..."]
    }
    
    try:
        # Realistic transitions to keep frontend dynamic
        time.sleep(0.4)
        TASKS[task_id]["progress"] = 35
        TASKS[task_id]["message"] = "Initializing parsing pipelines..."
        TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Initializing parsing pipelines...")
        
        time.sleep(0.4)
        TASKS[task_id]["progress"] = 65
        TASKS[task_id]["message"] = "Sending document to Docling engine..."
        TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Sending document to Docling engine (Isolated Process)...")
        
        # Run actual docling parser engine in isolated process
        q = multiprocessing.Queue()
        process = multiprocessing.Process(target=parser_worker, args=(file_path, q))
        process.start()
        
        res = None
        while process.is_alive():
            if TASKS[task_id].get("cancel_requested"):
                TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Cancel requested! Terminating process...")
                process.terminate()
                process.join()
                TASKS[task_id] = {
                    "status": "failed",
                    "progress": 100,
                    "message": "Extraction cancelled by user.",
                    "error": "Cancelled by user",
                    "logs": TASKS[task_id]["logs"] + [f"[{time.strftime('%H:%M:%S')}] Process forcefully terminated. Memory freed."]
                }
                return # Exit thread immediately
                
            try:
                res = q.get(timeout=1.0)
                break
            except pyqueue.Empty:
                pass
                
        if res is None and process.exitcode != 0:
             TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Process crashed (Exit code: {process.exitcode}). Possible Memory Issue.")
             TASKS[task_id] = {
                    "status": "failed",
                    "progress": 100,
                    "message": "System crashed during extraction.",
                    "error": "Process crashed, likely due to OOM (Out Of Memory) or internal error.",
                    "logs": TASKS[task_id]["logs"]
             }
             return
             
        if res is None:
             res = {"success": False, "error": "Unknown error: Process exited without returning data."}
        
        config = load_config()
        md_path_dir = config.get("md_path", "")
        if not md_path_dir or not os.path.exists(md_path_dir):
            md_path_dir = os.path.dirname(file_path)
            
        if res.get("success"):
            TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Engine returned success.")
            TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Markdown conversion completed. Length: {len(res['text'])} chars.")
            
            # Save to disk
            base_name = os.path.splitext(filename)[0]
            out_path = os.path.join(md_path_dir, f"{base_name}_extracted.md")
            try:
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(res["text"])
                TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Saved Markdown to {out_path}")
            except Exception as e:
                TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Failed to save Markdown: {e}")
                
            TASKS[task_id] = {
                "status": "completed",
                "progress": 100,
                "message": "Extraction complete.",
                "result": {
                    "text": "", # Removed text from response to save bandwidth/UI rendering
                    "device_used": res.get("device_used", "unknown"),
                    "warning": res.get("warning"),
                    "saved_path": out_path
                },
                "logs": TASKS[task_id]["logs"] + [f"[{time.strftime('%H:%M:%S')}] Extraction complete."]
            }
        else:
            TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] Engine returned failure: {res.get('error')}")
            TASKS[task_id] = {
                "status": "failed",
                "progress": 100,
                "message": "Extraction failed.",
                "error": res.get("error", "Unknown parser error"),
                "logs": TASKS[task_id]["logs"] + [f"[{time.strftime('%H:%M:%S')}] Extraction failed."]
            }
    except Exception as e:
        TASKS[task_id]["logs"].append(f"[{time.strftime('%H:%M:%S')}] System error: {str(e)}")
        TASKS[task_id] = {
            "status": "failed",
            "progress": 100,
            "message": "System error occurred.",
            "error": str(e),
            "logs": TASKS[task_id]["logs"]
        }
    finally:
        # We no longer delete the file because it is the user's original local file
        pass

@app.route("/api/process-local-file", methods=["POST"])
def api_process_local_file():
    data = request.json or {}
    file_path = data.get("file_path")
    
    if not file_path or not os.path.exists(file_path):
        return jsonify({"success": False, "error": "Invalid or missing file path"}), 400
        
    filename = os.path.basename(file_path)
    task_id = str(uuid.uuid4())
    
    # Launch async processing in a background worker thread
    thread = threading.Thread(target=async_parse_task, args=(task_id, file_path))
    thread.daemon = True
    thread.start()
    
    return jsonify({
        "success": True,
        "task_id": task_id,
        "filename": filename
    })

@app.route("/api/status/<task_id>", methods=["GET"])
def api_status(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"success": False, "error": "Task session not found"}), 404
    return jsonify({"success": True, "task": task})

@app.route("/api/cancel/<task_id>", methods=["POST"])
def api_cancel(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"success": False, "error": "Task not found"}), 404
        
    if task.get("status") == "processing":
        task["cancel_requested"] = True
        return jsonify({"success": True, "message": "Cancel signal sent"})
        
    return jsonify({"success": False, "error": "Task is not currently processing"})

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
