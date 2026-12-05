from flask import Flask

from database import init_db

app = Flask(__name__)
init_db()


@app.get("/")
def home():
    return "<h1>Expense Tracker</h1>"


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
