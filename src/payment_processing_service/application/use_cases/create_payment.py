from dataclasses import dataclass
from typing import final

from loguru import logger
from opentelemetry import trace

from payment_processing_service.application.dtos.payment import PaymentDTO
from payment_processing_service.application.interfaces.serialization import PaymentSerializationMapperProtocol
from payment_processing_service.application.use_cases.get_payment_from_repo import (
    GetPaymentByIdempotencyKeyFromRepoUseCase,
    GetPaymentByIdFromRepoUseCase,
)
from payment_processing_service.application.use_cases.publish_payment_to_broker import PublishPaymentToBrokerUseCase
from payment_processing_service.application.use_cases.save_payment_to_repo import SavePaymentToRepoUseCase
from payment_processing_service.infrastructures.external.prometheus import PAYMENT_AMOUNT, PAYMENTS_TOTAL

tracer = trace.get_tracer(__name__)


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class CreatePaymentUseCase:
    """Сценарий создания платежа, включаю сохранение в репозиторий, публикацию уведомления в брокере сообщений."""

    get_payment_by_id_from_repo_use_case: GetPaymentByIdFromRepoUseCase
    get_payment_by_idempotency_key_from_repo_use_case: GetPaymentByIdempotencyKeyFromRepoUseCase
    save_payment_to_repo_use_case: SavePaymentToRepoUseCase
    publish_payment_to_broker_use_case: PublishPaymentToBrokerUseCase
    infrastructure_payment_mapper: PaymentSerializationMapperProtocol

    async def __call__(self, payment_dto: PaymentDTO) -> PaymentDTO | None:
        """Выполняет сценарий создания платежа."""
        with tracer.start_as_current_span(
            "create_payment",
            attributes={f"payment.{k}": v for k, v in self.infrastructure_payment_mapper.to_dict(payment_dto).items()},
        ) as span:
            # Шаг 1: проверка наличия платежа по idempotency_key
            with tracer.start_as_current_span("check_exist_payment") as check_exist_span:
                exist_payment_dto = await self.get_payment_by_idempotency_key_from_repo_use_case(
                    str(payment_dto.idempotency_key)
                )
                if exist_payment_dto:
                    logger.info(f"Payment found, idempotency_key={payment_dto.idempotency_key}")
                    check_exist_span.set_attribute("payment.id", exist_payment_dto.id)
                    return exist_payment_dto

            # Шаг 2: сохранение платежа
            with tracer.start_as_current_span("save_payment"):
                await self.save_payment_to_repo_use_case(payment_dto)
                PAYMENTS_TOTAL.labels(currency=payment_dto.currency.value, status=payment_dto.status.value).inc()
                PAYMENT_AMOUNT.labels(currency=payment_dto.currency.value).observe(float(payment_dto.amount))

            # Шаг 3: публикация уведомления
            with tracer.start_as_current_span("publish_payment"):
                try:
                    await self.publish_payment_to_broker_use_case(payment_dto)
                except:
                    logger.warning(
                        f"Failed to publish payment notification to message broker (non-critical), id={payment_dto.id}"
                    )

            logger.info(f"Payment successfully created, id={payment_dto.id}")
            return await self.get_payment_by_id_from_repo_use_case(str(payment_dto.id))
