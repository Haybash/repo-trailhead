"""In-memory store."""

from . import models
from .models import Item


class Store:
    def __init__(self) -> None:
        self.items: list[Item] = []

    def add(self, item: models.Item) -> None:
        self.items.append(item)
