from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, joinedload, selectinload

from app.api.v1.auth import add_auth_audit, require_government_admin, require_super_admin
from app.database import get_db
from app.models import (
    AuditLog,
    AuthSession,
    City,
    CustomerProfile,
    CustomerReport,
    Permission,
    Product,
    ProductBatch,
    ProductQrCode,
    ProductScan,
    ProductSerial,
    RefreshToken,
    Region,
    Role,
    SecurityAlert,
    StaffProfile,
    User,
)
from app.schemas import (
    AdminAuditLogItem,
    AdminAuditLogListResponse,
    AdminCityLocation,
    AdminCityWrite,
    AdminCustomerReportItem,
    AdminCustomerReportListResponse,
    AdminDashboard,
    AdminLocationsResponse,
    AdminProfile,
    AdminRegionLocation,
    AdminRegionWrite,
    AdminRolePermissions,
    AdminScanItem,
    AdminScanListResponse,
    AdminUserDetail,
    AdminUserItem,
    AdminUserListResponse,
    AdminUserRoleUpdate,
    AdminUserStatusUpdate,
    BatchSubmitterItem,
    BatchSubmitterListResponse,
    DashboardStats,
    GovernmentStaffCreate,
    GovernmentStaffUpdate,
    PermissionCatalogItem,
    ProductStatusCounts,
    RecentScan,
    RegisteredCustomerDetail,
    RegisteredCustomerItem,
    RegisteredCustomerListResponse,
    RoleWrite,
    ScanActivity,
)
from app.security import hash_password

router = APIRouter(prefix="/admin", tags=["government administration"])


@router.get("/me", response_model=AdminProfile)
def get_admin_profile(
    user: Annotated[User, Depends(require_government_admin)],
) -> AdminProfile:
    return AdminProfile(
        username=user.username,
        roles=sorted(role.name for role in user.roles),
        permissions=sorted(
            {
                permission.key
                for role in user.roles
                if role.is_active and role.scope == "GOVERNMENT"
                for permission in role.permissions
            }
        ),
        is_super_admin=any(role.is_super_admin for role in user.roles),
        must_change_password=user.must_change_password,
    )


@router.get("/dashboard", response_model=AdminDashboard)
def get_admin_dashboard(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
) -> AdminDashboard:
    now = datetime.now(UTC)
    scan_since = now - timedelta(days=7)

    total_products = db.scalar(select(func.count()).select_from(Product)) or 0
    scans_last_7_days = (
        db.scalar(
            select(func.count())
            .select_from(ProductScan)
            .where(
                ProductScan.scanned_at >= scan_since,
                ProductScan.result == "VERIFIED",
                ProductScan.scan_type != "SYSTEM_REGISTRATION",
            )
        )
        or 0
    )
    open_security_alerts = (
        db.scalar(
            select(func.count()).select_from(SecurityAlert).where(SecurityAlert.status == "OPEN")
        )
        or 0
    )
    expired_batches = (
        db.scalar(
            select(func.count())
            .select_from(ProductBatch)
            .where(ProductBatch.expiry_date < func.current_date())
        )
        or 0
    )

    product_status = {
        status_name: count
        for status_name, count in db.execute(
            select(Product.approval_status, func.count()).group_by(Product.approval_status)
        )
    }
    total_submitted_products = total_products - product_status.get("DRAFT", 0)
    decided_products = sum(
        product_status.get(status_name, 0)
        for status_name in ("APPROVED", "REJECTED", "SUSPENDED", "RECALLED")
    )
    total_batches = db.scalar(select(func.count()).select_from(ProductBatch)) or 0
    inspected_batches = (
        db.scalar(
            select(func.count())
            .select_from(ProductBatch)
            .where(ProductBatch.inspection_status.in_(("PASSED", "FAILED")))
        )
        or 0
    )

    scan_day = func.date(ProductScan.scanned_at)
    scan_activity = [
        ScanActivity(
            date=day.isoformat() if hasattr(day, "isoformat") else str(day),
            count=count,
        )
        for day, count in db.execute(
            select(scan_day, func.count())
            .where(
                ProductScan.scanned_at >= scan_since,
                ProductScan.result == "VERIFIED",
                ProductScan.scan_type != "SYSTEM_REGISTRATION",
            )
            .group_by(scan_day)
            .order_by(scan_day)
        )
    ]

    recent_scans = [
        RecentScan(
            id=str(scan_id),
            product=product_name or "Unknown product",
            result=result,
            scanned_at=scanned_at.isoformat(),
            city=city_name,
        )
        for scan_id, product_name, result, scanned_at, city_name in db.execute(
            select(
                ProductScan.id, Product.name, ProductScan.result, ProductScan.scanned_at, City.name
            )
            .select_from(ProductScan)
            .outerjoin(ProductSerial, ProductSerial.id == ProductScan.product_serial_id)
            .outerjoin(ProductBatch, ProductBatch.id == ProductSerial.batch_id)
            .outerjoin(
                Product,
                Product.id == func.coalesce(ProductScan.product_id, ProductBatch.product_id),
            )
            .outerjoin(City, City.id == ProductScan.city_id)
            .where(ProductScan.scan_type != "SYSTEM_REGISTRATION")
            .order_by(ProductScan.scanned_at.desc())
            .limit(10)
        )
    ]

    return AdminDashboard(
        stats=DashboardStats(
            total_products=total_products,
            scans_last_7_days=scans_last_7_days,
            open_security_alerts=open_security_alerts,
            expired_batches=expired_batches,
        ),
        scan_activity=scan_activity,
        product_status=ProductStatusCounts(
            registered=product_status.get("DRAFT", 0),
            published=product_status.get("APPROVED", 0),
            pending_review=product_status.get("PENDING_REVIEW", 0),
            rejected=product_status.get("REJECTED", 0),
            suspended=product_status.get("SUSPENDED", 0),
            recalled=product_status.get("RECALLED", 0),
        ),
        workflow_progress={
            "submitted_products": total_submitted_products,
            "total_products": total_products,
            "decided_products": decided_products,
            "total_submitted_products": total_submitted_products,
            "inspected_batches": inspected_batches,
            "total_batches": total_batches,
        },
        recent_scans=recent_scans,
    )


@router.get("/audit-logs", response_model=AdminAuditLogListResponse)
def list_admin_audit_logs(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=180),
    event_type: str | None = Query(default=None, max_length=64),
) -> AdminAuditLogListResponse:
    statement = select(AuditLog, User.username).outerjoin(
        User, User.id == AuditLog.actor_user_id
    )
    count_statement = select(func.count()).select_from(AuditLog).outerjoin(
        User, User.id == AuditLog.actor_user_id
    )
    if search and search.strip():
        term = f"%{search.strip()}%"
        search_filter = or_(
            AuditLog.event_type.ilike(term),
            User.username.ilike(term),
            AuditLog.resource_type.ilike(term),
            AuditLog.resource_id.ilike(term),
        )
        statement = statement.where(search_filter)
        count_statement = count_statement.where(search_filter)
    if event_type:
        statement = statement.where(AuditLog.event_type == event_type)
        count_statement = count_statement.where(AuditLog.event_type == event_type)
    total = db.scalar(count_statement) or 0
    rows = db.execute(
        statement.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return AdminAuditLogListResponse(
        items=[
            AdminAuditLogItem(
                id=log.id,
                event_type=log.event_type,
                actor_username=username,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                metadata=log.event_metadata,
                created_at=log.created_at,
            )
            for log, username in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/locations", response_model=AdminLocationsResponse)
def list_admin_locations(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
) -> AdminLocationsResponse:
    regions = db.scalars(
        select(Region)
        .options(selectinload(Region.cities))
        .order_by(Region.created_at.desc(), Region.id.desc())
    ).all()
    return AdminLocationsResponse(
        regions=[
            AdminRegionLocation(
                id=region.id,
                name=region.name,
                cities=[
                    AdminCityLocation(id=city.id, name=city.name)
                    for city in sorted(
                        region.cities,
                        key=lambda city: (city.created_at, city.id.int),
                        reverse=True,
                    )
                ],
            )
            for region in regions
        ]
    )


@router.post("/locations/regions", response_model=AdminRegionLocation)
def create_admin_region(
    payload: AdminRegionWrite,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_government_admin)],
) -> AdminRegionLocation:
    region = Region(name=payload.name)
    db.add(region)
    try:
        db.flush()
        add_auth_audit(
            db,
            "admin.location.region_created",
            request,
            actor_user_id=admin.id,
            metadata={"region_id": str(region.id)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A region with this name already exists") from None
    return AdminRegionLocation(id=region.id, name=region.name, cities=[])


@router.put("/locations/regions/{region_id}", response_model=AdminRegionLocation)
def update_admin_region(
    region_id: UUID,
    payload: AdminRegionWrite,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_government_admin)],
) -> AdminRegionLocation:
    region = db.get(Region, region_id)
    if region is None:
        raise HTTPException(status_code=404, detail="Region not found")
    region.name = payload.name
    try:
        db.flush()
        add_auth_audit(
            db,
            "admin.location.region_updated",
            request,
            actor_user_id=admin.id,
            metadata={"region_id": str(region.id)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A region with this name already exists") from None
    return AdminRegionLocation(
        id=region.id,
        name=region.name,
        cities=[
            AdminCityLocation(id=city.id, name=city.name)
            for city in sorted(region.cities, key=lambda city: city.name)
        ],
    )


@router.post("/locations/cities", response_model=AdminCityLocation)
def create_admin_city(
    payload: AdminCityWrite,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_government_admin)],
) -> AdminCityLocation:
    if db.get(Region, payload.region_id) is None:
        raise HTTPException(status_code=404, detail="Region not found")
    city = City(name=payload.name, region_id=payload.region_id)
    db.add(city)
    try:
        db.flush()
        add_auth_audit(
            db,
            "admin.location.city_created",
            request,
            actor_user_id=admin.id,
            metadata={"city_id": str(city.id), "region_id": str(city.region_id)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A city with this name already exists in the selected region",
        ) from None
    return AdminCityLocation(id=city.id, name=city.name)


@router.put("/locations/cities/{city_id}", response_model=AdminCityLocation)
def update_admin_city(
    city_id: UUID,
    payload: AdminCityWrite,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_government_admin)],
) -> AdminCityLocation:
    city = db.get(City, city_id)
    if city is None:
        raise HTTPException(status_code=404, detail="City not found")
    if db.get(Region, payload.region_id) is None:
        raise HTTPException(status_code=404, detail="Region not found")
    city.name = payload.name
    city.region_id = payload.region_id
    try:
        db.flush()
        add_auth_audit(
            db,
            "admin.location.city_updated",
            request,
            actor_user_id=admin.id,
            metadata={"city_id": str(city.id), "region_id": str(city.region_id)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A city with this name already exists in the selected region",
        ) from None
    return AdminCityLocation(id=city.id, name=city.name)


@router.get("/scans", response_model=AdminScanListResponse)
def list_admin_scans(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    result: str | None = Query(
        default=None,
        pattern=(
            r"^(VERIFIED|NOT_APPROVED|EXPIRED|RECALLED|SUSPENDED|INVALID_QR|"
            r"SUSPICIOUS_QR|UNDER_INVESTIGATION|SUSPICIOUS|UNKNOWN)$"
        ),
    ),
    scan_type: str | None = Query(
        default=None,
        pattern=r"^(CUSTOMER_QR_SCAN|ADMIN_VERIFICATION|SYSTEM_REGISTRATION)$",
    ),
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = Query(default=None, max_length=180),
) -> AdminScanListResponse:
    filters = []
    if result:
        filters.append(ProductScan.result == result)
    if scan_type:
        filters.append(ProductScan.scan_type == scan_type)
    if date_from:
        filters.append(
            ProductScan.scanned_at
            >= datetime(date_from.year, date_from.month, date_from.day, tzinfo=UTC)
        )
    if date_to:
        day_after = date_to + timedelta(days=1)
        filters.append(
            ProductScan.scanned_at
            < datetime(
                day_after.year,
                day_after.month,
                day_after.day,
                tzinfo=UTC,
            )
        )
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must be on or before date_to")
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Product.name.ilike(term),
                Product.product_code.ilike(term),
                Product.serial_number.ilike(term),
                ProductBatch.batch_code.ilike(term),
                ProductSerial.serial_number.ilike(term),
                ProductScan.result.ilike(term),
                ProductScan.scan_type.ilike(term),
            )
        )
    repeat_counts_by_serial = (
        select(
            ProductScan.product_serial_id.label("serial_id"),
            func.count().label("repeat_count"),
        )
        .where(
            ProductScan.product_serial_id.is_not(None),
            ProductScan.scan_type.in_(("CUSTOMER_QR_SCAN", "ADMIN_VERIFICATION")),
        )
        .group_by(ProductScan.product_serial_id)
        .subquery()
    )
    repeat_counts_by_token = (
        select(
            ProductScan.token_hash.label("token_hash"),
            func.count().label("repeat_count"),
        )
        .where(
            ProductScan.token_hash.is_not(None),
            ProductScan.scan_type.in_(("CUSTOMER_QR_SCAN", "ADMIN_VERIFICATION")),
        )
        .group_by(ProductScan.token_hash)
        .subquery()
    )
    scan_statement = (
        select(
            ProductScan,
            Product.name,
            Product.id,
            Product.product_code,
            Product.image_path,
            Product.primary_image_url,
            Product.secondary_image_url,
            ProductBatch.batch_code,
            func.coalesce(ProductSerial.serial_number, Product.serial_number),
            case(
                (
                    case(
                        (ProductSerial.id.is_not(None), ProductSerial.qr_revoked_at),
                        else_=ProductQrCode.qr_revoked_at,
                    ).is_not(None),
                    "REVOKED",
                ),
                (
                    case(
                        (ProductSerial.id.is_not(None), ProductSerial.qr_active),
                        else_=ProductQrCode.qr_active,
                    ).is_(True),
                    "ACTIVE",
                ),
                else_="INACTIVE",
            ),
            Product.approval_status,
            func.coalesce(
                repeat_counts_by_serial.c.repeat_count,
                repeat_counts_by_token.c.repeat_count,
                0,
            ),
        )
        .select_from(ProductScan)
        .outerjoin(ProductSerial, ProductSerial.id == ProductScan.product_serial_id)
        .outerjoin(
            repeat_counts_by_serial,
            repeat_counts_by_serial.c.serial_id == ProductScan.product_serial_id,
        )
        .outerjoin(
            repeat_counts_by_token,
            repeat_counts_by_token.c.token_hash == ProductScan.token_hash,
        )
        .outerjoin(
            ProductBatch,
            ProductBatch.id == func.coalesce(ProductScan.batch_id, ProductSerial.batch_id),
        )
        .outerjoin(
            Product,
            Product.id == func.coalesce(ProductScan.product_id, ProductBatch.product_id),
        )
        .outerjoin(ProductQrCode, ProductQrCode.product_id == Product.id)
        .where(*filters)
    )
    total_source = scan_statement.with_only_columns(ProductScan.id).order_by(None).subquery()
    total = db.scalar(select(func.count()).select_from(total_source)) or 0
    rows = db.execute(
        scan_statement
        .order_by(ProductScan.scanned_at.desc(), ProductScan.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return AdminScanListResponse(
        items=[
            AdminScanItem(
                id=scan.id,
                result=scan.result,
                scan_type=scan.scan_type,
                scanned_at=scan.scanned_at,
                product_name=product_name,
                product_code=product_code,
                product_image_url=(
                    f"/api/v1/admin/products/{resolved_product_id}/image"
                    if image_path and resolved_product_id
                    else None
                ),
                primary_image_url=primary_image_url,
                secondary_image_url=secondary_image_url,
                batch_code=batch_code,
                serial_number=serial_number,
                qr_status=qr_status,
                approval_status=approval_status,
                customer_id=scan.scanned_by_user_id,
                repeat_count=repeat_count,
            )
            for (
                scan,
                product_name,
                resolved_product_id,
                product_code,
                image_path,
                primary_image_url,
                secondary_image_url,
                batch_code,
                serial_number,
                qr_status,
                approval_status,
                repeat_count,
            ) in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )


def _customer_profile_location(
    db: Session,
    profile: CustomerProfile,
) -> tuple[UUID | None, str | None, str | None]:
    if profile.city_id is None:
        return None, None, None
    city = db.get(City, profile.city_id)
    if city is None:
        return profile.city_id, None, None
    region = db.get(Region, city.region_id)
    return profile.city_id, city.name, region.name if region is not None else None


@router.get("/users/customers", response_model=RegisteredCustomerListResponse)
def list_registered_customers(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=180),
    account_status: str | None = Query(default=None, pattern=r"^(ACTIVE|SUSPENDED)$"),
) -> RegisteredCustomerListResponse:
    filters = [Role.name == "CUSTOMER"]
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                User.username.ilike(term),
                CustomerProfile.display_name.ilike(term),
                CustomerProfile.phone_number.ilike(term),
                CustomerProfile.email.ilike(term),
            )
        )
    if account_status == "ACTIVE":
        filters.append(User.is_active.is_(True))
    elif account_status == "SUSPENDED":
        filters.append(User.is_active.is_(False))

    id_query = (
        select(User.id)
        .select_from(User)
        .join(CustomerProfile, CustomerProfile.user_id == User.id)
        .join(User.roles)
        .where(*filters)
        .distinct()
    )
    total = db.scalar(select(func.count()).select_from(id_query.subquery())) or 0
    users = db.scalars(
        select(User)
        .options(joinedload(User.customer_profile), selectinload(User.roles))
        .join(CustomerProfile, CustomerProfile.user_id == User.id)
        .join(User.roles)
        .where(*filters)
        .distinct()
        .order_by(CustomerProfile.created_at.desc(), User.id.desc(), User.username)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = []
    for user in users:
        profile = user.customer_profile
        if profile is None:
            continue
        items.append(
            RegisteredCustomerItem(
                id=user.id,
                full_name=profile.display_name or "",
                phone_number=profile.phone_number,
                email=profile.email,
                registration_date=profile.created_at,
                account_status="ACTIVE" if user.is_active else "SUSPENDED",
            )
        )
    return RegisteredCustomerListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/customer-reports", response_model=AdminCustomerReportListResponse)
def list_admin_customer_reports(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=180),
    status: str | None = Query(
        default=None,
        pattern=r"^(OPEN|IN_REVIEW|RESOLVED|DISMISSED)$",
    ),
    report_type: str | None = Query(default=None, pattern=r"^[A-Z_]{1,64}$"),
) -> AdminCustomerReportListResponse:
    reporter = aliased(User)
    profile = aliased(CustomerProfile)
    filters = []
    if status:
        filters.append(CustomerReport.status == status)
    if report_type:
        filters.append(CustomerReport.report_type == report_type)
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                CustomerReport.report_type.ilike(term),
                CustomerReport.description.ilike(term),
                Product.name.ilike(term),
                reporter.username.ilike(term),
                profile.display_name.ilike(term),
                profile.phone_number.ilike(term),
            )
        )

    def joined_query():
        return (
            select(CustomerReport.id)
            .select_from(CustomerReport)
            .outerjoin(Product, Product.id == CustomerReport.product_id)
            .outerjoin(reporter, reporter.id == CustomerReport.reporter_user_id)
            .outerjoin(profile, profile.user_id == reporter.id)
            .where(*filters)
        )

    total = db.scalar(
        select(func.count()).select_from(joined_query().distinct().subquery())
    ) or 0
    rows = db.execute(
        select(
            CustomerReport,
            Product.name,
            profile.display_name,
            profile.phone_number,
            reporter.username,
        )
        .select_from(CustomerReport)
        .outerjoin(Product, Product.id == CustomerReport.product_id)
        .outerjoin(reporter, reporter.id == CustomerReport.reporter_user_id)
        .outerjoin(profile, profile.user_id == reporter.id)
        .where(*filters)
        .order_by(CustomerReport.created_at.desc(), CustomerReport.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return AdminCustomerReportListResponse(
        items=[
            AdminCustomerReportItem(
                id=report.id,
                product_name=product_name,
                customer_name=display_name or username,
                customer_phone=phone_number,
                report_type=report.report_type,
                description=report.description,
                status=report.status,
                created_at=report.created_at,
                resolved_at=report.resolved_at,
            )
            for report, product_name, display_name, phone_number, username in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/users/customers/{user_id}", response_model=RegisteredCustomerDetail)
def get_registered_customer(
    user_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
) -> RegisteredCustomerDetail:
    user = db.scalar(
        select(User)
        .options(joinedload(User.customer_profile), selectinload(User.roles))
        .join(User.roles)
        .where(User.id == user_id, Role.name == "CUSTOMER")
        .distinct()
    )
    if user is None or user.customer_profile is None:
        raise HTTPException(status_code=404, detail="Registered customer not found")
    profile = user.customer_profile
    city_id, city_name, region_name = _customer_profile_location(db, profile)
    return RegisteredCustomerDetail(
        id=user.id,
        username=user.username,
        full_name=profile.display_name or "",
        phone_number=profile.phone_number,
        email=profile.email,
        registration_date=profile.created_at,
        account_status="ACTIVE" if user.is_active else "SUSPENDED",
        phone_verified_at=profile.phone_verified_at,
        city_id=city_id,
        city=city_name,
        region=region_name,
    )


@router.get("/users", response_model=AdminUserListResponse)
def list_admin_users(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=180),
    role_name: str | None = Query(default=None, max_length=120),
    account_status: str | None = Query(default=None, pattern=r"^(ACTIVE|SUSPENDED)$"),
) -> AdminUserListResponse:
    base = (
        select(User)
        .options(
            selectinload(User.roles),
            selectinload(User.customer_profile),
            selectinload(User.staff_profile),
        )
        .select_from(User)
        .join(User.roles)
        .where(Role.scope == "GOVERNMENT")
    )
    count_query = (
        select(func.count(func.distinct(User.id)))
        .select_from(User)
        .join(User.roles)
        .where(Role.scope == "GOVERNMENT")
    )
    if role_name:
        base = base.where(Role.name == role_name)
        count_query = count_query.where(Role.name == role_name)
    if search and search.strip():
        term = f"%{search.strip()}%"
        base = base.outerjoin(CustomerProfile, CustomerProfile.user_id == User.id).outerjoin(
            StaffProfile, StaffProfile.user_id == User.id
        ).where(
            or_(
                User.username.ilike(term),
                CustomerProfile.display_name.ilike(term),
                StaffProfile.full_name.ilike(term),
                StaffProfile.email.ilike(term),
                StaffProfile.phone_number.ilike(term),
            )
        )
        count_query = count_query.outerjoin(
            CustomerProfile, CustomerProfile.user_id == User.id
        ).outerjoin(StaffProfile, StaffProfile.user_id == User.id).where(
            or_(
                User.username.ilike(term),
                CustomerProfile.display_name.ilike(term),
                StaffProfile.full_name.ilike(term),
                StaffProfile.email.ilike(term),
                StaffProfile.phone_number.ilike(term),
            )
        )
    if account_status == "ACTIVE":
        base = base.where(User.is_active.is_(True))
        count_query = count_query.where(User.is_active.is_(True))
    elif account_status == "SUSPENDED":
        base = base.where(User.is_active.is_(False))
        count_query = count_query.where(User.is_active.is_(False))

    total = db.scalar(count_query) or 0
    base = base.distinct()
    users = db.scalars(
        base.order_by(User.created_at.desc(), User.id.desc(), User.username)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        AdminUserItem(
            id=user.id,
            username=user.username,
            display_name=(
                user.staff_profile.full_name
                if user.staff_profile
                else user.customer_profile.display_name
                if user.customer_profile and user.customer_profile.display_name
                else None
            ),
            full_name=user.staff_profile.full_name if user.staff_profile else None,
            email=user.staff_profile.email if user.staff_profile else None,
            phone_number=user.staff_profile.phone_number if user.staff_profile else None,
            roles=sorted(role.name for role in user.roles),
            role_id=user.roles[0].id if len(user.roles) == 1 else None,
            is_super_admin=any(role.is_super_admin for role in user.roles),
            account_status="ACTIVE" if user.is_active else "SUSPENDED",
            registration_date=user.created_at,
        )
        for user in users
    ]
    return AdminUserListResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/batch-submitters", response_model=BatchSubmitterListResponse)
def list_batch_submitters(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=180),
) -> BatchSubmitterListResponse:
    filters = [User.is_active.is_(True), Role.is_active.is_(True)]
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                User.username.ilike(term),
                CustomerProfile.display_name.ilike(term),
                StaffProfile.full_name.ilike(term),
            )
        )
    base = (
        select(User.id)
        .select_from(User)
        .join(User.roles)
        .outerjoin(CustomerProfile, CustomerProfile.user_id == User.id)
        .outerjoin(StaffProfile, StaffProfile.user_id == User.id)
        .where(*filters)
        .distinct()
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    users = db.scalars(
        select(User)
        .options(selectinload(User.roles), joinedload(User.customer_profile), joinedload(User.staff_profile))
        .join(User.roles)
        .outerjoin(CustomerProfile, CustomerProfile.user_id == User.id)
        .outerjoin(StaffProfile, StaffProfile.user_id == User.id)
        .where(*filters)
        .distinct()
        .order_by(User.username)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return BatchSubmitterListResponse(
        items=[
            BatchSubmitterItem(
                id=user.id,
                username=user.username,
                display_name=(
                    user.staff_profile.full_name
                    if user.staff_profile
                    else user.customer_profile.display_name
                    if user.customer_profile
                    else None
                ),
            )
            for user in users
        ],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/users/{user_id}", response_model=AdminUserDetail)
def get_admin_user(
    user_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
) -> AdminUserDetail:
    user = db.scalar(
        select(User)
        .options(selectinload(User.roles), joinedload(User.customer_profile))
        .options(selectinload(User.staff_profile))
        .where(User.id == user_id)
    )
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    customer_detail = None
    if user.customer_profile is not None:
        profile = user.customer_profile
        city_id, city_name, region_name = _customer_profile_location(db, profile)
        customer_detail = RegisteredCustomerDetail(
            id=user.id,
            username=user.username,
            full_name=profile.display_name or "",
            phone_number=profile.phone_number,
            email=profile.email,
            registration_date=profile.created_at,
            account_status="ACTIVE" if user.is_active else "SUSPENDED",
            phone_verified_at=profile.phone_verified_at,
            city_id=city_id,
            city=city_name,
            region=region_name,
        )
    return AdminUserDetail(
        id=user.id,
        username=user.username,
        full_name=user.staff_profile.full_name if user.staff_profile else None,
        email=user.staff_profile.email if user.staff_profile else None,
        phone_number=user.staff_profile.phone_number if user.staff_profile else None,
        roles=sorted(role.name for role in user.roles),
        role_id=user.roles[0].id if len(user.roles) == 1 else None,
        is_super_admin=any(role.is_super_admin for role in user.roles),
        account_status="ACTIVE" if user.is_active else "SUSPENDED",
        registration_date=user.created_at,
        failed_login_attempts=user.failed_login_attempts,
        locked_until=user.locked_until,
        customer_profile=customer_detail,
    )


@router.get("/roles", response_model=list[AdminRolePermissions])
def list_admin_roles(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_super_admin)],
) -> list[AdminRolePermissions]:
    roles = db.scalars(
        select(Role)
        .options(selectinload(Role.permissions), joinedload(Role.created_by))
        .order_by(Role.scope, Role.name)
    ).all()
    return [_admin_role_response(role) for role in roles]


ROLE_MODULE_LABELS = {
    "dashboard": "Dashboard",
    "batch_management": "Batch Management",
    "product_management": "Product Management",
    "product_approval": "Product Approval",
    "qr_code_management": "QR Code Management",
    "printing": "Printing",
    "customer_management": "Customer Management",
    "reports": "Reports",
    "audit_logs": "Audit Logs",
    "user_management": "User Management",
    "role_management": "Role Management",
    "system_settings": "System Settings",
}


def _normalized_phone_expression(column):
    normalized = column
    for character in ("+", " ", "-", "(", ")", ".", "\t"):
        normalized = func.replace(normalized, character, "")
    return normalized


def _admin_role_response(role: Role) -> AdminRolePermissions:
    return AdminRolePermissions(
        id=role.id,
        name=role.name,
        display_name=role.name,
        description=role.description,
        scope=role.scope,
        permissions=sorted(permission.key for permission in role.permissions),
        is_active=role.is_active,
        is_super_admin=role.is_super_admin,
        created_by=role.created_by.username if role.created_by else None,
        created_at=role.created_at,
        updated_at=role.updated_at,
    )


@router.get("/permissions", response_model=list[PermissionCatalogItem])
def list_permissions(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_super_admin)],
) -> list[PermissionCatalogItem]:
    return [
        PermissionCatalogItem(
            key=permission.key,
            module=permission.module,
            module_label=ROLE_MODULE_LABELS[permission.module],
            action=permission.action,
            label=permission.label,
        )
        for permission in db.scalars(select(Permission).order_by(Permission.module, Permission.action))
    ]


@router.get("/roles/{role_id}", response_model=AdminRolePermissions)
def get_admin_role(
    role_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_super_admin)],
) -> AdminRolePermissions:
    role = db.scalar(
        select(Role)
        .options(selectinload(Role.permissions), joinedload(Role.created_by))
        .where(Role.id == role_id)
    )
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    return _admin_role_response(role)


@router.post("/roles", response_model=AdminRolePermissions, status_code=201)
def create_admin_role(
    payload: RoleWrite,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_super_admin)],
) -> AdminRolePermissions:
    permissions = db.scalars(
        select(Permission).where(Permission.key.in_(set(payload.permission_keys)))
    ).all()
    if len(permissions) != len(set(payload.permission_keys)):
        raise HTTPException(status_code=422, detail="One or more permissions are unavailable")
    role = Role(
        name=payload.name.strip(),
        description=payload.description.strip(),
        scope="GOVERNMENT",
        is_active=payload.is_active,
        created_by_user_id=actor.id,
        permissions=permissions,
    )
    db.add(role)
    try:
        db.flush()
        add_auth_audit(
            db,
            "admin.role.created",
            request,
            actor_user_id=actor.id,
            metadata={"role_id": str(role.id), "name": role.name, "permission_keys": payload.permission_keys},
        )
        if payload.permission_keys:
            add_auth_audit(
                db,
                "admin.role.permissions_updated",
                request,
                actor_user_id=actor.id,
                metadata={
                    "role_id": str(role.id),
                    "added_permissions": sorted(set(payload.permission_keys)),
                    "removed_permissions": [],
                },
            )
        db.commit()
        db.refresh(role)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A role with this name already exists") from None
    return _admin_role_response(role)


@router.patch("/roles/{role_id}", response_model=AdminRolePermissions)
def update_admin_role(
    role_id: UUID,
    payload: RoleWrite,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_super_admin)],
) -> AdminRolePermissions:
    role = db.scalar(
        select(Role).options(selectinload(Role.permissions), joinedload(Role.created_by))
        .where(Role.id == role_id)
    )
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    if role.scope == "CUSTOMER":
        raise HTTPException(status_code=403, detail="The customer system role cannot be modified")
    if role.is_super_admin and not payload.is_active:
        raise HTTPException(status_code=403, detail="The protected Super Admin role cannot be deactivated")
    permissions = db.scalars(
        select(Permission).where(Permission.key.in_(set(payload.permission_keys)))
    ).all()
    if len(permissions) != len(set(payload.permission_keys)):
        raise HTTPException(status_code=422, detail="One or more permissions are unavailable")
    previous_permissions = sorted(permission.key for permission in role.permissions)
    role.name = payload.name.strip()
    role.description = payload.description.strip()
    role.is_active = payload.is_active
    role.permissions = permissions
    role.updated_at = datetime.now(UTC)
    try:
        add_auth_audit(
            db,
            "admin.role.updated",
            request,
            actor_user_id=actor.id,
            metadata={
                "role_id": str(role.id),
                "name": role.name,
                "previous_permissions": previous_permissions,
                "new_permissions": payload.permission_keys,
                "is_active": role.is_active,
            },
        )
        new_permissions = sorted(permission.key for permission in permissions)
        if previous_permissions != new_permissions:
            add_auth_audit(
                db,
                "admin.role.permissions_updated",
                request,
                actor_user_id=actor.id,
                metadata={
                    "role_id": str(role.id),
                    "added_permissions": sorted(set(new_permissions) - set(previous_permissions)),
                    "removed_permissions": sorted(set(previous_permissions) - set(new_permissions)),
                },
            )
        db.commit()
        db.refresh(role)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A role with this name already exists") from None
    return _admin_role_response(role)


@router.delete("/roles/{role_id}", status_code=204)
def delete_admin_role(
    role_id: UUID,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_super_admin)],
) -> Response:
    role = db.scalar(select(Role).options(selectinload(Role.users)).where(Role.id == role_id))
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found")
    if role.is_super_admin or role.scope == "CUSTOMER":
        raise HTTPException(status_code=403, detail="This system role cannot be deleted")
    if role.users:
        raise HTTPException(status_code=409, detail="A role assigned to users cannot be deleted")
    add_auth_audit(
        db,
        "admin.role.deleted",
        request,
        actor_user_id=actor.id,
        metadata={"role_id": str(role.id), "name": role.name},
    )
    db.delete(role)
    db.commit()
    return Response(status_code=204)


@router.post("/users/government-staff", response_model=AdminUserItem)
def create_government_staff(
    payload: GovernmentStaffCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_super_admin)],
) -> AdminUserItem:
    username = payload.username.strip().lower()
    if db.scalar(select(User.id).where(User.username == username)) is not None:
        raise HTTPException(status_code=409, detail="A user with this username already exists")
    role = db.scalar(select(Role).where(Role.id == payload.role_id, Role.is_active.is_(True)))
    if role is None or role.scope != "GOVERNMENT" or role.is_super_admin:
        raise HTTPException(status_code=422, detail="Select an active, assignable government role")
    duplicate_contact = db.scalar(
        select(StaffProfile.id).where(
            (func.lower(StaffProfile.email) == payload.email)
            | (StaffProfile.phone_number == payload.phone_number)
        )
    )
    duplicate_customer_contact = db.scalar(
        select(CustomerProfile.id).where(
            (func.lower(CustomerProfile.email) == payload.email)
            | (_normalized_phone_expression(CustomerProfile.phone_number) == payload.phone_number.lstrip("+"))
        )
    )
    if duplicate_contact or duplicate_customer_contact:
        raise HTTPException(status_code=409, detail="A user with this email or phone number already exists")
    user = User(
        username=username,
        password_hash=hash_password(payload.password),
        is_active=payload.is_active,
        roles=[role],
        staff_profile=StaffProfile(
            full_name=payload.full_name,
            email=payload.email,
            phone_number=payload.phone_number,
        ),
    )
    db.add(user)
    try:
        db.flush()
        add_auth_audit(
            db,
            "admin.staff.created",
            request,
            actor_user_id=actor.id,
            metadata={
                "target_user_id": str(user.id),
                "username": username,
                "role_id": str(role.id),
                "account_status": "ACTIVE" if user.is_active else "INACTIVE",
            },
        )
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A user with this username, email, or phone already exists") from None
    return AdminUserItem(
        id=user.id,
        username=user.username,
        display_name=payload.full_name,
        full_name=payload.full_name,
        email=payload.email,
        phone_number=payload.phone_number,
        roles=[role.name],
        role_id=role.id,
        is_super_admin=False,
        account_status="ACTIVE" if user.is_active else "SUSPENDED",
        registration_date=user.created_at,
    )


@router.patch("/users/{user_id}/roles", response_model=AdminUserItem)
def update_admin_user_roles(
    user_id: UUID,
    payload: AdminUserRoleUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_super_admin)],
) -> AdminUserItem:
    target = db.scalar(select(User).options(selectinload(User.roles)).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if any(role.is_super_admin for role in target.roles) and target.id != actor.id:
        raise HTTPException(status_code=403, detail="Another Super Admin account cannot be modified")
    role_name = payload.role_names[0]
    current_super_admin_role = next(
        (role for role in target.roles if role.is_super_admin),
        None,
    )
    if current_super_admin_role is not None and role_name != current_super_admin_role.name:
        raise HTTPException(status_code=403, detail="The protected Super Admin role cannot be changed")
    role = db.scalar(select(Role).where(Role.name == role_name, Role.is_active.is_(True)))
    if role is None:
        raise HTTPException(status_code=409, detail="The requested role is unavailable")
    current_super_admin = any(item.is_super_admin for item in target.roles)
    if role.is_super_admin and not current_super_admin:
        raise HTTPException(status_code=403, detail="The Super Admin role cannot be assigned to staff")
    if current_super_admin and role.id != current_super_admin_role.id:
        raise HTTPException(status_code=403, detail="The protected Super Admin role cannot be changed")
    previous_roles = sorted(item.name for item in target.roles)
    target.roles = [role]
    now = datetime.now(UTC)
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.session_id.in_(select(AuthSession.id).where(AuthSession.user_id == target.id)),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    add_auth_audit(
        db,
        "admin.user.roles_updated",
        request,
        actor_user_id=actor.id,
        metadata={
            "target_user_id": str(target.id),
            "previous_roles": previous_roles,
            "new_roles": [role.name],
        },
    )
    db.commit()
    db.refresh(target)
    return AdminUserItem(
        id=target.id,
        username=target.username,
        full_name=target.staff_profile.full_name if target.staff_profile else None,
        email=target.staff_profile.email if target.staff_profile else None,
        phone_number=target.staff_profile.phone_number if target.staff_profile else None,
        roles=sorted(item.name for item in target.roles),
        role_id=target.roles[0].id if len(target.roles) == 1 else None,
        is_super_admin=any(item.is_super_admin for item in target.roles),
        account_status="ACTIVE" if target.is_active else "SUSPENDED",
        registration_date=target.created_at,
    )


@router.patch("/users/{user_id}", response_model=AdminUserItem)
def update_government_staff(
    user_id: UUID,
    payload: GovernmentStaffUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_super_admin)],
) -> AdminUserItem:
    target = db.scalar(
        select(User)
        .options(selectinload(User.roles), selectinload(User.staff_profile))
        .where(User.id == user_id)
    )
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if not any(role.scope == "GOVERNMENT" for role in target.roles):
        raise HTTPException(status_code=422, detail="Only government staff accounts can be edited here")
    if any(role.is_super_admin for role in target.roles):
        raise HTTPException(status_code=403, detail="Super Admin account details cannot be changed here")
    fields = payload.model_dump(exclude_unset=True)
    profile = target.staff_profile
    profile_values = {
        key: fields[key]
        for key in ("full_name", "email", "phone_number")
        if key in fields and fields[key] is not None
    }
    if profile is None and set(profile_values) != {"full_name", "email", "phone_number"}:
        raise HTTPException(status_code=422, detail="Full name, email, and phone number are required")
    username = fields.get("username")
    if username is not None and username != target.username:
        if db.scalar(select(User.id).where(User.username == username, User.id != target.id)):
            raise HTTPException(status_code=409, detail="A user with this username already exists")
        target.username = username
    if profile_values:
        normalized_email = profile_values.get("email", profile.email if profile else None)
        normalized_phone = profile_values.get("phone_number", profile.phone_number if profile else None)
        if db.scalar(
            select(StaffProfile.id).where(
                StaffProfile.user_id != target.id,
                (func.lower(StaffProfile.email) == normalized_email)
                | (StaffProfile.phone_number == normalized_phone),
            )
        ) or db.scalar(
            select(CustomerProfile.id).where(
                (func.lower(CustomerProfile.email) == normalized_email)
                | (
                    _normalized_phone_expression(CustomerProfile.phone_number)
                    == normalized_phone.lstrip("+")
                )
            )
        ):
            raise HTTPException(status_code=409, detail="A user with this email or phone number already exists")
        if profile is None:
            profile = StaffProfile(user_id=target.id, **profile_values)
            db.add(profile)
        else:
            for key, value in profile_values.items():
                setattr(profile, key, value)
    if "password" in fields and fields["password"] is not None:
        target.password_hash = hash_password(fields["password"])
    role_changed = False
    previous_role_names = sorted(role.name for role in target.roles)
    if "role_id" in fields and fields["role_id"] is not None:
        role = db.scalar(
            select(Role).where(Role.id == fields["role_id"], Role.is_active.is_(True))
        )
        if role is None or role.scope != "GOVERNMENT" or role.is_super_admin:
            raise HTTPException(status_code=422, detail="Select an active, assignable government role")
        if any(current.is_super_admin for current in target.roles):
            raise HTTPException(status_code=403, detail="The protected Super Admin role cannot be changed")
        role_changed = target.roles != [role]
        target.roles = [role]
    if "is_active" in fields and fields["is_active"] is not None:
        if any(role.is_super_admin for role in target.roles) and not fields["is_active"]:
            raise HTTPException(status_code=403, detail="The protected Super Admin account cannot be deactivated")
        if target.id == actor.id and not fields["is_active"]:
            raise HTTPException(status_code=403, detail="You cannot deactivate your own account")
        target.is_active = fields["is_active"]
        if target.is_active:
            target.failed_login_attempts = 0
            target.locked_until = None
        else:
            now = datetime.now(UTC)
            db.execute(
                update(AuthSession)
                .where(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            db.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.session_id.in_(
                        select(AuthSession.id).where(AuthSession.user_id == target.id)
                    ),
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
    add_auth_audit(
        db,
        "admin.staff.updated",
        request,
        actor_user_id=actor.id,
        metadata={
            "target_user_id": str(target.id),
            "changed_fields": sorted(key for key in fields if key not in {"password", "confirm_password"}),
        },
    )
    if role_changed:
        add_auth_audit(
            db,
            "admin.user.roles_updated",
            request,
            actor_user_id=actor.id,
            metadata={
                "target_user_id": str(target.id),
                "previous_roles": previous_role_names,
                "new_roles": [role.name],
            },
        )
    if "is_active" in fields:
        add_auth_audit(
            db,
            "admin.user.status_updated",
            request,
            actor_user_id=actor.id,
            metadata={
                "target_user_id": str(target.id),
                "new_status": "ACTIVE" if target.is_active else "SUSPENDED",
            },
        )
    try:
        db.commit()
        db.refresh(target)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A user with these account details already exists") from None
    profile = target.staff_profile
    return AdminUserItem(
        id=target.id,
        username=target.username,
        display_name=profile.full_name if profile else None,
        full_name=profile.full_name if profile else None,
        email=profile.email if profile else None,
        phone_number=profile.phone_number if profile else None,
        roles=sorted(role.name for role in target.roles),
        role_id=target.roles[0].id if len(target.roles) == 1 else None,
        is_super_admin=any(role.is_super_admin for role in target.roles),
        account_status="ACTIVE" if target.is_active else "SUSPENDED",
        registration_date=target.created_at,
    )


@router.patch("/users/{user_id}/status", response_model=AdminUserItem)
def update_admin_user_status(
    user_id: UUID,
    payload: AdminUserStatusUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_super_admin)],
) -> AdminUserItem:
    target = db.scalar(
        select(User)
        .options(selectinload(User.roles))
        .where(User.id == user_id)
    )
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if not payload.is_active:
        if any(role.is_super_admin for role in target.roles):
            raise HTTPException(status_code=403, detail="The Super Admin account cannot be suspended")
        if target.id == actor.id:
            raise HTTPException(status_code=403, detail="You cannot suspend your own account")
    previous_status = "ACTIVE" if target.is_active else "SUSPENDED"
    target.is_active = payload.is_active
    if payload.is_active:
        target.failed_login_attempts = 0
        target.locked_until = None
    else:
        now = datetime.now(UTC)
        db.execute(
            update(AuthSession)
            .where(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.session_id.in_(select(AuthSession.id).where(AuthSession.user_id == target.id)),
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
    add_auth_audit(
        db,
        "admin.user.status_updated",
        request,
        actor_user_id=actor.id,
        metadata={
            "target_user_id": str(target.id),
            "previous_status": previous_status,
            "new_status": "ACTIVE" if payload.is_active else "SUSPENDED",
        },
    )
    db.commit()
    db.refresh(target)
    return AdminUserItem(
        id=target.id,
        username=target.username,
        full_name=target.staff_profile.full_name if target.staff_profile else None,
        email=target.staff_profile.email if target.staff_profile else None,
        phone_number=target.staff_profile.phone_number if target.staff_profile else None,
        roles=sorted(role.name for role in target.roles),
        role_id=target.roles[0].id if len(target.roles) == 1 else None,
        is_super_admin=any(role.is_super_admin for role in target.roles),
        account_status="ACTIVE" if target.is_active else "SUSPENDED",
        registration_date=target.created_at,
    )
