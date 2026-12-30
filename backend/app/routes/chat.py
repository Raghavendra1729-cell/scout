"""The candidate's side. No login: the private token in the link is the key.

The candidate sees only the questions and their own answers: never rules, results or the CV."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import AfterValidator, BaseModel, Field

from app import answers, chat, db, interviews
from app.ai.client import ModelError

router = APIRouter(prefix="/api/chat")


def _text(value):
    value = value.replace("\x00", "").strip()
    if not value:
        raise ValueError("Write an answer.")
    return value


class Answer(BaseModel):
    text: Annotated[str, Field(max_length=2000), AfterValidator(_text)]
    reply_to: int


def _find(connection, token):
    found = connection.execute(
        """select i.id, i.status, cardinality(i.rule_ids) as questions, j.title from candidates c
           join interviews i on i.candidate_id = c.id join jobs j on j.id = c.job_id
           where c.invite_token = %s order by i.id desc limit 1""", [token]).fetchone()
    if found is None:
        raise HTTPException(404, "This link does not work. Ask the hiring team for a new one.")
    return found


def _state(request, token):
    with db.connect(request.app.state.database_url) as connection:
        interview = _find(connection, token)
        said = interviews.messages(connection, interview["id"])
    since_their_last = said[max((i for i, m in enumerate(said) if m["sender"] == "candidate"), default=0):]
    # Whether Scout has assessed the answers is not the candidate's business.
    status = "finished" if interview["status"] == "assessed" else interview["status"]
    return {"job_title": interview["title"], "status": status, "questions": interview["questions"],
            "offer_person": any(m["text"] == chat.PERSON_NOTE for m in since_their_last),
            # Follow-ups share a number with their main question.
            "question_number": len({m["rule_id"] for m in said if m["sender"] == "scout"}),
            "messages": [{"id": m["id"], "from": m["sender"], "text": m["text"]} for m in said]}


def _interview_id(request, token):
    with db.connect(request.app.state.database_url) as connection:
        return _find(connection, token)["id"]


def _do(action):
    try:
        action()
    except chat.Moved as error:
        raise HTTPException(409, str(error))


def _assess_if_finished(state, interview_id):
    try:
        answers.assess(state.database_url, interview_id, state.model)
    except ModelError:
        pass  # the answers are saved; the manager can ask for them to be assessed again


@router.get("/{token}")
def get_chat(token: str, request: Request):
    # If the server stopped just after saving an answer, the next question is added now.
    state = request.app.state
    chat.advance(state.database_url, _interview_id(request, token), state.model)
    return _state(request, token)


@router.post("/{token}/start")
def start(token: str, request: Request):
    _do(lambda: chat.start(request.app.state.database_url, _interview_id(request, token)))
    return _state(request, token)


@router.post("/{token}/answer")
def answer(token: str, body: Answer, request: Request):
    state, interview_id = request.app.state, _interview_id(request, token)
    _do(lambda: chat.answer(state.database_url, interview_id, body.reply_to, body.text, state.model))
    _assess_if_finished(state, interview_id)
    return _state(request, token)


@router.post("/{token}/person")
def person(token: str, request: Request):
    _do(lambda: chat.ask_for_person(request.app.state.database_url, _interview_id(request, token)))
    return _state(request, token)
