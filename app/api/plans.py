"""계획 라우터 (F3015 · F3016)

계획의 원본은 Spring Boot 가 가진다. 이 라우터는 같은 형식으로 Spring 의 계획 API 를 부른다.
FastAPI 문서(/docs)에서도 대화 · 계획 · 로그 API 를 한곳에서 확인할 수 있게 둔 것이다.
"""
from fastapi import APIRouter, HTTPException

from .. import plan_client
from ..schemas import PlanIn, PlanOut, PlanSaveResult

router = APIRouter(prefix="/api/plans", tags=["plans"])


def _call(fn, *args):
    try:
        return fn(*args)
    except plan_client.PlanServiceError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.post("", response_model=PlanSaveResult, status_code=201)
def create_plan(plan: PlanIn):
    return _call(plan_client.create, plan.model_dump(mode="json"))


@router.get("", response_model=list[PlanOut])
def list_plans():
    return _call(plan_client.list_all)


@router.get("/{plan_id}", response_model=PlanOut)
def get_plan(plan_id: int):
    return _call(plan_client.get, plan_id)


@router.put("/{plan_id}", response_model=PlanSaveResult)
def update_plan(plan_id: int, plan: PlanIn):
    return _call(plan_client.update, plan_id, plan.model_dump(mode="json"))


@router.delete("/{plan_id}", status_code=204)
def delete_plan(plan_id: int):
    _call(plan_client.delete, plan_id)
