"""SQLAlchemy data models."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(AsyncAttrs, DeclarativeBase):
    pass


class Vendor(Base):
    __tablename__ = "vendor"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    registered: Mapped[datetime] = mapped_column()
    name: Mapped[str] = mapped_column(String(64))
    empty_spool_weight: Mapped[Optional[float]] = mapped_column(comment="The weight of an empty spool.")
    comment: Mapped[Optional[str]] = mapped_column(String(1024))
    filaments: Mapped[list["Filament"]] = relationship(back_populates="vendor")
    external_id: Mapped[Optional[str]] = mapped_column(String(256))
    extra: Mapped[list["VendorField"]] = relationship(
        back_populates="vendor",
        cascade="save-update, merge, delete, delete-orphan",
        lazy="joined",
    )


class Filament(Base):
    __tablename__ = "filament"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    registered: Mapped[datetime] = mapped_column()
    name: Mapped[Optional[str]] = mapped_column(String(64))
    vendor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vendor.id"))
    vendor: Mapped[Optional["Vendor"]] = relationship(back_populates="filaments")
    spools: Mapped[list["Spool"]] = relationship(back_populates="filament")
    material: Mapped[Optional[str]] = mapped_column(String(64))
    price: Mapped[Optional[float]] = mapped_column()
    density: Mapped[float] = mapped_column()
    diameter: Mapped[float] = mapped_column()
    weight: Mapped[Optional[float]] = mapped_column(comment="The filament weight of a full spool (net weight).")
    spool_weight: Mapped[Optional[float]] = mapped_column(comment="The weight of an empty spool.")
    article_number: Mapped[Optional[str]] = mapped_column(String(64))
    comment: Mapped[Optional[str]] = mapped_column(String(1024))
    settings_extruder_temp: Mapped[Optional[int]] = mapped_column(comment="Overridden extruder temperature.")
    settings_bed_temp: Mapped[Optional[int]] = mapped_column(comment="Overridden bed temperature.")
    color_hex: Mapped[Optional[str]] = mapped_column(String(8))
    multi_color_hexes: Mapped[Optional[str]] = mapped_column(String(128))
    multi_color_direction: Mapped[Optional[str]] = mapped_column(String(16))
    external_id: Mapped[Optional[str]] = mapped_column(String(256))
    extra: Mapped[list["FilamentField"]] = relationship(
        back_populates="filament",
        cascade="save-update, merge, delete, delete-orphan",
        lazy="joined",
    )


class Spool(Base):
    __tablename__ = "spool"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    registered: Mapped[datetime] = mapped_column()
    first_used: Mapped[Optional[datetime]] = mapped_column()
    last_used: Mapped[Optional[datetime]] = mapped_column()
    price: Mapped[Optional[float]] = mapped_column()
    filament_id: Mapped[int] = mapped_column(ForeignKey("filament.id"))
    filament: Mapped["Filament"] = relationship(back_populates="spools")
    initial_weight: Mapped[Optional[float]] = mapped_column()
    spool_weight: Mapped[Optional[float]] = mapped_column()
    used_weight: Mapped[float] = mapped_column()
    location: Mapped[Optional[str]] = mapped_column(String(64))
    lot_nr: Mapped[Optional[str]] = mapped_column(String(64))
    comment: Mapped[Optional[str]] = mapped_column(String(1024))
    archived: Mapped[Optional[bool]] = mapped_column()
    extra: Mapped[list["SpoolField"]] = relationship(
        back_populates="spool",
        cascade="save-update, merge, delete, delete-orphan",
        lazy="joined",
    )


class Setting(Base):
    __tablename__ = "setting"

    key: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    value: Mapped[str] = mapped_column(Text())
    last_updated: Mapped[datetime] = mapped_column()


class VendorField(Base):
    __tablename__ = "vendor_field"

    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendor.id"), primary_key=True, index=True)
    vendor: Mapped["Vendor"] = relationship(back_populates="extra")
    key: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    value: Mapped[str] = mapped_column(Text())


class FilamentField(Base):
    __tablename__ = "filament_field"

    filament_id: Mapped[int] = mapped_column(ForeignKey("filament.id"), primary_key=True, index=True)
    filament: Mapped["Filament"] = relationship(back_populates="extra")
    key: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    value: Mapped[str] = mapped_column(Text())


class SpoolField(Base):
    __tablename__ = "spool_field"

    spool_id: Mapped[int] = mapped_column(ForeignKey("spool.id"), primary_key=True, index=True)
    spool: Mapped["Spool"] = relationship(back_populates="extra")
    key: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    value: Mapped[str] = mapped_column(Text())


class Printer(Base):
    __tablename__ = "printer"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    registered: Mapped[datetime] = mapped_column()
    name: Mapped[str] = mapped_column(String(128))
    power_watts: Mapped[Optional[float]] = mapped_column(Float)
    depreciation_cost_per_hour: Mapped[Optional[float]] = mapped_column(Float)
    comment: Mapped[Optional[str]] = mapped_column(String(1024))
    cost_calculations: Mapped[list["CostCalculation"]] = relationship(back_populates="printer")


class CostCalculation(Base):
    __tablename__ = "cost_calculation"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    created: Mapped[datetime] = mapped_column()
    printer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("printer.id"))
    printer: Mapped[Optional["Printer"]] = relationship(back_populates="cost_calculations")
    filament_id: Mapped[Optional[int]] = mapped_column(ForeignKey("filament.id"))
    filament: Mapped[Optional["Filament"]] = relationship()
    print_time_hours: Mapped[Optional[float]] = mapped_column(Float)
    labor_time_hours: Mapped[Optional[float]] = mapped_column(Float)
    filament_weight_g: Mapped[Optional[float]] = mapped_column(Float)
    material_cost: Mapped[Optional[float]] = mapped_column(Float)
    energy_cost: Mapped[Optional[float]] = mapped_column(Float)
    energy_cost_per_kwh: Mapped[Optional[float]] = mapped_column(Float)
    depreciation_cost: Mapped[Optional[float]] = mapped_column(Float)
    labor_cost: Mapped[Optional[float]] = mapped_column(Float)
    labor_cost_per_hour: Mapped[Optional[float]] = mapped_column(Float)
    consumables_cost: Mapped[Optional[float]] = mapped_column(Float)
    failure_rate: Mapped[Optional[float]] = mapped_column(Float)
    markup_rate: Mapped[Optional[float]] = mapped_column(Float)
    base_price: Mapped[Optional[float]] = mapped_column(Float)
    uplifted_price: Mapped[Optional[float]] = mapped_column(Float)
    final_price: Mapped[Optional[float]] = mapped_column(Float)
    paid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    currency: Mapped[Optional[str]] = mapped_column(String(8))
    item_names: Mapped[Optional[str]] = mapped_column(String(512))
    notes: Mapped[Optional[str]] = mapped_column(String(1024))
    print_request_id: Mapped[Optional[int]] = mapped_column(ForeignKey("print_request.id"), unique=True, index=True)
    print_request: Mapped[Optional["PrintRequest"]] = relationship("PrintRequest", back_populates="cost_calculation")


class PrintRequest(Base):
    __tablename__ = "print_request"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    public_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    requester_name: Mapped[str] = mapped_column(String(128), nullable=False)
    requester_contact: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

    delivery_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    delivery_details: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    makerworld_url: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    additional_links_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    wanted_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    priority: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)

    other_filament_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    other_filament_description: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    color_assignment: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(32), nullable=False)

    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    internal_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    filaments: Mapped[list["PrintRequestFilament"]] = relationship(
        "PrintRequestFilament",
        back_populates="request",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    files: Mapped[list["PrintRequestFile"]] = relationship(
        "PrintRequestFile",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="PrintRequestFile.id",
    )
    cost_calculation: Mapped[Optional["CostCalculation"]] = relationship(
        "CostCalculation",
        back_populates="print_request",
        uselist=False,
    )


class PrintRequestFile(Base):
    __tablename__ = "print_request_file"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("print_request.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    stored_name: Mapped[str] = mapped_column(String(64), nullable=False)


class PrintRequestFilament(Base):
    __tablename__ = "print_request_filament"

    request_id: Mapped[int] = mapped_column(
        ForeignKey("print_request.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    filament_id: Mapped[int] = mapped_column(
        ForeignKey("filament.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    request: Mapped["PrintRequest"] = relationship("PrintRequest", back_populates="filaments")
    filament: Mapped["Filament"] = relationship("Filament", lazy="joined")
