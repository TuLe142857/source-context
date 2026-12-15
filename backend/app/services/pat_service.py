from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import AppException, ErrorCode
from app.core.security import generate_raw_pat_token
from app.model.pat import PAT
from app.model.user import User
from app.schemas.pat import PATCreateResponse, PATResponse


class PatService:
    def __init__(self, session: AsyncSession, current_user: User) -> None:
        self.session = session
        self.current_user = current_user

    async def create_token(
        self, name: str, expires_in_days: int | None = 365
    ) -> PATCreateResponse:
        raw_token, token_prefix, hashed_token = generate_raw_pat_token()

        expired_at = None
        if expires_in_days is not None:
            expired_at = datetime.now(UTC) + timedelta(days=expires_in_days)

        pat = PAT(
            user_id=self.current_user.id,
            name=name,
            token_prefix=token_prefix,
            hashed_token=hashed_token,
            expired_at=expired_at,
        )
        self.session.add(pat)
        await self.session.commit()
        await self.session.refresh(pat)

        return PATCreateResponse(
            id=pat.id,
            name=pat.name,
            raw_token=raw_token,
            token_prefix=pat.token_prefix,
            created_at=pat.created_at,
            expired_at=pat.expired_at,
            expires_at=pat.expired_at,
        )

    async def get_user_tokens(self) -> list[PATResponse]:
        """Lists every token of the current user, revoked ones included, newest first.

        Returns:
            list[PATResponse]: The user's tokens; ``is_revoked`` tells which still work.
        """
        stmt = (
            select(PAT)
            .where(PAT.user_id == self.current_user.id)
            .order_by(PAT.created_at.desc(), PAT.id.desc())
        )
        results = await self.session.scalars(stmt)
        pats = list(results.all())
        return [PATResponse.model_validate(p) for p in pats]

    async def revoke_token(self, token_id: int) -> None:
        stmt = select(PAT).where(
            PAT.id == token_id,
            PAT.user_id == self.current_user.id,
        )
        result = await self.session.scalars(stmt)
        pat = result.one_or_none()

        if pat is None:
            raise AppException(
                error_code=ErrorCode.RESOURCE_NOT_FOUND,
                message="Personal Access Token not found",
            )

        pat.is_revoked = True
        await self.session.commit()
