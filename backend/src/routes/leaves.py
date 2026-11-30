from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.cache import write_allowed
from src.domain.contract import WITHDRAWAL_RESOURCE
from src.enums import Role
from src.errors import Problem
from src.principal import current_user, require
from src.schemas.leaves import WithdrawalInput
from src.services import leaves


router = APIRouter(prefix=f"/{WITHDRAWAL_RESOURCE}", tags=["Leaf withdrawal"])


@router.post("", status_code=201)
def withdraw(data: WithdrawalInput, user=Depends(require(Role.ANALYST))):
    if not write_allowed(f"withdraw:{user['id']}", 12):
        raise Problem(429, "withdraw_limited", "Withdrawal quota reached.")
    return leaves.withdraw(data.leaf, data.reason, user["id"])


@router.get("")
def list_withdrawals(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    _user=Depends(current_user),
):
    return leaves.listing(limit)
