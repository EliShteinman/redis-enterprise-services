from pydantic import BaseModel

from redis_enterprise_services.steps.read_only_step import ReadOnlyStep


class Question(BaseModel):
    uid: int


class Answer(BaseModel):
    uid: int


KEPT: Answer = Answer(uid=1)
READ_AGAIN: Answer = Answer(uid=2)


class ReadAnswerStep(ReadOnlyStep[Question, Answer]):
    def read(self, *, step_input: Question) -> Answer:
        return Answer(uid=step_input.uid)


def outcome_with(*, kept_result: Answer | None) -> Answer | None:
    return ReadAnswerStep().find_outcome(
        step_input=Question(uid=READ_AGAIN.uid),
        kept_result=kept_result,
        keep_result_if_none_kept=lambda result: None,
    )


def test_a_kept_result_is_the_outcome_without_another_read() -> None:
    assert outcome_with(kept_result=KEPT) == KEPT


def test_without_a_kept_result_the_outcome_is_read_again() -> None:
    assert outcome_with(kept_result=None) == READ_AGAIN
