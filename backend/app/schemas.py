from pydantic import BaseModel, ConfigDict, Field


class TripExtraction(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    dc_number: str | None = Field(default=None, description="Delivery Challan (DC) number if mentioned, or null")
    stops: list[str] = Field(
        default_factory=list,
        description="Ordered list of stops/checkpoints in English from origin to destination",
    )
    price: float | None = Field(default=None, description="Total freight/trip price in INR (number only)")
    trip_date: str | None = Field(default=None, alias="date", description="Trip/bill date in DD-MM-YYYY format")


class SessionCreate(BaseModel):
    title: str | None = None
    customer_name: str = "Walk-in / Cash"


class SessionUpdate(BaseModel):
    title: str | None = None
    customer_name: str | None = None


class EntryCreate(BaseModel):
    date: str | None = None
    dc_number: str | None = None
    route: str | None = None
    price: float | None = None


class EntryUpdate(BaseModel):
    date: str | None = None
    dc_number: str | None = None
    route: str | None = None
    price: float | str | None = None
