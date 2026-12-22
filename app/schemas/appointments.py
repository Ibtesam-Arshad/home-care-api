class AdminDoctorCycleOut(BaseModel):
    doctor_id: str
    doctor_name: str
    pmdc_number: str
    specialty: str
    visits_count: int
    gross_pkr: int
    commission_pkr: float
    refund_adjustments_pkr: float
    net_pkr: float
    bank_name: str
    account_title: str
    masked_bank_account: str


class AdminPayoutBatchItemOut(PayoutBatchOut):
    doctor_id: str
    doctor_name: str
    pmdc_number: str


class AdminPayoutOverviewOut(BaseModel):
    current_cycle_gross_pkr: int
    current_cycle_commission_pkr: float
    current_cycle_refunds_pkr: float
    current_cycle_net_pkr: float
    historical_gross_pkr: int
    historical_commission_pkr: float
    historical_net_pkr: float
    total_batches_count: int
    upcoming_doctors: list[AdminDoctorCycleOut]
    history: list[AdminPayoutBatchItemOut]