# Smart Task Manager — Complete CRUD Version

## Features
- Create tasks with title and description
- View all tasks and dashboard counts
- Edit tasks
- Mark tasks complete / pending
- Delete tasks
- SQLite persistence
- Responsive browser UI
- FastAPI Swagger documentation

## Run on Windows
Open a terminal in this folder, then run:

```bat
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
uvicorn main:app --reload --port 8001
```

Open:
- App: http://127.0.0.1:8001
- API docs: http://127.0.0.1:8001/docs

The database `tasks.db` is created automatically in this folder.
