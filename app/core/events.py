import json
import threading
import uuid
from collections import deque
from datetime import datetime
from queue import Queue


class UnifiedEventManager:
    """Small in-process pub/sub event bus for Flask SSE clients."""

    def __init__(self, history_limit=500):
        self._lock = threading.Lock()
        self._subscribers = []
        self._history = deque(maxlen=history_limit)

    @staticmethod
    def _timestamp():
        return datetime.now().isoformat(timespec="seconds")

    def publish(self, event_type, status, message="", task_id=None, agent_id=None,
                progress=None, data=None):
        event = {
            "event_id": str(uuid.uuid4()),
            "task_id": task_id,
            "agent_id": agent_id,
            "event_type": event_type,
            "status": status,
            "progress": progress,
            "timestamp": self._timestamp(),
            "message": str(message or "")[:500],
            "data": data or {},
        }
        with self._lock:
            self._history.append(event)
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            subscriber.put(event)
        return event

    def subscribe(self):
        queue = Queue()
        with self._lock:
            self._subscribers.append(queue)
            replay = list(self._history)[-50:]
        for event in replay:
            queue.put(event)
        return queue

    def unsubscribe(self, queue):
        with self._lock:
            if queue in self._subscribers:
                self._subscribers.remove(queue)

    def history(self, limit=100):
        with self._lock:
            return list(self._history)[-max(1, min(limit, 500)):][::-1]

    @staticmethod
    def format_sse(event):
        return "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
