from sqlalchemy import Column, Integer, String, Text, ForeignKey
from app.database import Base

class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    name = Column(String, nullable=False)
    avatar_url = Column(String, nullable=True)
    role = Column(String, default="member", nullable=False)

# --- НОВАЯ МОДЕЛЬ ---
class Task(Base):
    __tablename__ = "tasks"

    task_id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    status = Column(String, default="todo")  # todo / in_progress / review / done
    priority = Column(String, default="Средний")
    points = Column(Integer, default=0)
    assignee = Column(String, nullable=True)
    deadline = Column(String, nullable=True)
    sprint_id = Column(String, default="1")