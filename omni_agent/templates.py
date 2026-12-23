"""Small runnable starter projects."""
from pathlib import Path

TEMPLATES = {
    "Website (HTML, CSS, JS)": {
        "index.html": '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
                      '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
                      '<title>My site</title>\n<link rel="stylesheet" href="style.css">\n</head>\n<body>\n'
                      '<h1>Hello</h1>\n<button id="go">Click me</button>\n<script src="app.js"></script>\n'
                      '</body>\n</html>\n',
        "style.css": "body { font-family: system-ui, sans-serif; max-width: 40rem; margin: 3rem auto; }\n",
        "app.js": "document.getElementById('go').onclick = () => alert('It works');\n",
    },
    "Flask web app": {
        "app.py": 'from flask import Flask\n\napp = Flask(__name__)\n\n\n@app.get("/")\ndef home():\n'
                  '    return "<h1>Hello from Flask</h1>"\n',
        "requirements.txt": "flask\n",
    },
    "Python script": {
        "main.py": 'def main():\n    print("Hello")\n\n\nif __name__ == "__main__":\n    main()\n',
    },
}


def create(name, folder):
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise ValueError("Choose an empty folder or a new name.")
    folder.mkdir(parents=True, exist_ok=True)
    files = {**TEMPLATES[name], "README.md": f"# {folder.name}\n\nStarter: {name}.\n"}
    for filename, content in files.items():
        (folder / filename).write_text(content, "utf-8")
    return folder
