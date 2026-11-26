from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.database import engine, Base, get_db
from app.models import User, Task
from app.security import hash_password, verify_password, create_access_token, get_current_user

# Автоматически создает таблицы в SQLite при запуске
Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("\nСервер запущен: http://localhost:8000 (Ctrl+C для выхода)")
    print("Swagger UI (тестирование): http://localhost:8000/docs")
    print("\nДоступные эндпоинты:")
    for route in app.routes:
        if hasattr(route, "methods") and route.path.startswith("/api"):
            methods = ", ".join(route.methods)
            print(f"  [{methods}] http://localhost:8000{route.path}")
    print()
    yield


app = FastAPI(title="Backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Схемы запросов ---
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    name: str = Field(..., min_length=1)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


# --- Эндпоинты авторизации ---
@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED, tags=["Auth"])
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(status_code=400, detail="Email уже зарегистрирован")

    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        name=data.name,
        role="member"
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"user_id": user.user_id, "email": user.email, "name": user.name, "role": user.role}


@app.post("/api/auth/login", tags=["Auth"])
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверный email или пароль")

    token = create_access_token(user_id=user.user_id, role=user.role)
    return {"access_token": token, "token_type": "bearer"}


@app.get("/api/users/me", tags=["Users"])
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "user_id": current_user.user_id,
        "email": current_user.email,
        "name": current_user.name,
        "role": current_user.role
    }


class UpdateProfileRequest(BaseModel):
    name: str = Field(..., min_length=1)
    email: EmailStr


@app.patch("/api/users/me", tags=["Users"])
def update_me(
    data: UpdateProfileRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    existing = db.query(User).filter(
        User.email == data.email,
        User.user_id != current_user.user_id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email уже занят")

    current_user.name = data.name
    current_user.email = data.email
    db.commit()
    db.refresh(current_user)

    return {
        "user_id": current_user.user_id,
        "email": current_user.email,
        "name": current_user.name,
        "role": current_user.role,
    }


# --- ИИ-помощник (заглушка) ---
class DecomposeRequest(BaseModel):
    prompt: str
    context_task_id: int | None = None


class BulkTaskItem(BaseModel):
    title: str
    description: str | None = None


class BulkTasksRequest(BaseModel):
    tasks: list[BulkTaskItem]


@app.post("/api/assistant/decompose", tags=["AI"])
def decompose(data: DecomposeRequest):
    base = data.prompt.strip() or "Задача"
    subtasks = [
        {"title": f"{base}: шаг 1 — анализ", "description": "Собрать требования и уточнить детали."},
        {"title": f"{base}: шаг 2 — реализация", "description": "Написать основную логику."},
        {"title": f"{base}: шаг 3 — проверка", "description": "Протестировать и отдать на ревью."},
    ]
    return {
        "message": f"Вот 3 подзадачи для «{base}». Отметьте нужные и нажмите «Применить».",
        "subtasks": subtasks,
    }


# --- Схемы для задач ---
class TaskCreate(BaseModel):
    title: str
    description: str = ""
    status: str = "todo"
    priority: str = "Средний"
    points: int = 0
    assignee: str | None = None
    deadline: str | None = None
    sprintId: str = Field(default="1", alias="sprint_id") # <-- ИСПРАВЛЕНО


class TaskOut(TaskCreate):
    task_id: int

    class Config:
        from_attributes = True
        populate_by_name = True # <-- ИСПРАВЛЕНО


# --- Эндпоинты для задач ---
@app.get("/api/tasks", response_model=list[TaskOut], tags=["Tasks"])
def list_tasks(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(Task).all()


@app.post("/api/tasks", response_model=TaskOut, tags=["Tasks"])
def create_task(data: TaskCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    new_task = Task(
        title=data.title,
        description=data.description,
        status=data.status,
        priority=data.priority,
        points=data.points,
        assignee=data.assignee,
        deadline=data.deadline,
        sprint_id=data.sprintId, # <-- берем из правильного поля
    )
    db.add(new_task)
    db.commit()
    db.refresh(new_task)
    return new_task


@app.post("/api/tasks/bulk", tags=["Tasks"])
def bulk_create_tasks(data: BulkTasksRequest, db: Session = Depends(get_db)):
    created = []
    for t in data.tasks:
        new_task = Task(
            title=t.title,
            description=t.description or "",
            status="todo",
            priority="Средний",
            points=3,
            sprint_id="1"
        )
        db.add(new_task)
        created.append(new_task)
    db.commit()
    for t in created:
        db.refresh(t)
    return {"created": len(created), "tasks": [{"task_id": t.task_id, "title": t.title} for t in created]}