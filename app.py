from flask import Flask, render_template

from database import get_expenses, init_db

app = Flask(__name__)
init_db()


@app.get("/")
def home():
    expenses = get_expenses()
    return render_template("index.html", expenses=expenses)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
