from ...fields import ORMModel


class EventOut(ORMModel):
    code: str
    title: str
