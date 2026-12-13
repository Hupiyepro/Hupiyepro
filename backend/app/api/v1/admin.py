from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, joinedload, selectinload

from app.api.v1.auth import add_auth_audit, require_government_admin
from app.database import get_db
from app.models import (
    AuthSession,
    City,
    CustomerProfile,
    CustomerReport,
    Product,
    ProductBatch,
    ProductQrCode,
    ProductScan,
    ProductSerial,
    RefreshToken,
    Region,
    Role,
    SecurityAlert,
    User,
)
from app.schemas import (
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
    DashboardStats,
    GovernmentStaffCreate,
    ProductStatusCounts,
    RecentScan,
    RegisteredCustomerDetail,
    RegisteredCustomerItem,
    RegisteredCustomerListResponse,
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


PROTECTED_SUPER_ADMIN_USERNAMES = {"government-admin"}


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
    role_name: str | None = Query(default=None, pattern=r"^(ADMIN_GOVERNMENT|CUSTOMER)$"),
    account_status: str | None = Query(default=None, pattern=r"^(ACTIVE|SUSPENDED)$"),
) -> AdminUserListResponse:
    base = (
        select(User)
        .options(selectinload(User.roles), selectinload(User.customer_profile))
        .select_from(User)
    )
    count_query = select(func.count(func.distinct(User.id))).select_from(User)
    if role_name:
        base = base.join(User.roles).where(Role.name == role_name)
        count_query = count_query.select_from(User).join(User.roles).where(Role.name == role_name)
    else:
        base = base.join(User.roles).distinct()
        count_query = count_query.select_from(User).join(User.roles)
    if search and search.strip():
        term = f"%{search.strip()}%"
        base = base.outerjoin(CustomerProfile, CustomerProfile.user_id == User.id).where(
            or_(User.username.ilike(term), CustomerProfile.display_name.ilike(term))
        )
        count_query = count_query.outerjoin(
            CustomerProfile, CustomerProfile.user_id == User.id
        ).where(or_(User.username.ilike(term), CustomerProfile.display_name.ilike(term)))
    if account_status == "ACTIVE":
        base = base.where(User.is_active.is_(True))
        count_query = count_query.where(User.is_active.is_(True))
    elif account_status == "SUSPENDED":
        base = base.where(User.is_active.is_(False))
        count_query = count_query.where(User.is_active.is_(False))

    total = db.scalar(count_query) or 0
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
                user.customer_profile.display_name
                if user.customer_profile and user.customer_profile.display_name
                else None
            ),
            roles=sorted(role.name for role in user.roles),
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


@router.get("/users/{user_id}", response_model=AdminUserDetail)
def get_admin_user(
    user_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
) -> AdminUserDetail:
    user = db.scalar(
        select(User)
        .options(selectinload(User.roles), joinedload(User.customer_profile))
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
        roles=sorted(role.name for role in user.roles),
        account_status="ACTIVE" if user.is_active else "SUSPENDED",
        registration_date=user.created_at,
        failed_login_attempts=user.failed_login_attempts,
        locked_until=user.locked_until,
        customer_profile=customer_detail,
    )


@router.get("/roles", response_model=list[AdminRolePermissions])
def list_admin_roles(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(require_government_admin)],
) -> list[AdminRolePermissions]:
    existing = set(db.scalars(select(Role.name)).all())
    roles = []
    if "ADMIN_GOVERNMENT" in existing:
        roles.append(
            AdminRolePermissions(
                name="ADMIN_GOVERNMENT",
                display_name="Government Administrator",
                description="Authorized government account with protected administrative access.",
                scope="GOVERNMENT",
                permissions=[
                    "Product management",
                    "Product approval",
                    "QR management",
                    "Price control",
                    "Customer management",
                    "User and role management",
                    "Reports",
                    "Audit review",
                ],
            )
        )
    if "CUSTOMER" in existing:
        roles.append(
            AdminRolePermissions(
                name="CUSTOMER",
                display_name="Customer",
                description="Public customer account with access to private customer features.",
                scope="CUSTOMER",
                permissions=[
                    "Public catalog",
                    "Saved products",
                    "QR verification",
                    "Customer reports",
                    "Profile and sessions",
                ],
            )
        )
    return roles


@router.post("/users/government-staff", response_model=AdminUserItem)
def create_government_staff(
    payload: GovernmentStaffCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_government_admin)],
) -> AdminUserItem:
    username = payload.username.strip().lower()
    if db.scalar(select(User.id).where(User.username == username)) is not None:
        raise HTTPException(status_code=409, detail="A user with this username already exists")
    role = db.scalar(select(Role).where(Role.name == "ADMIN_GOVERNMENT"))
    if role is None:
        raise HTTPException(status_code=409, detail="The existing government role is unavailable")
    user = User(
        username=username,
        password_hash=hash_password(payload.password),
        is_active=True,
        roles=[role],
    )
    db.add(user)
    try:
        db.flush()
        add_auth_audit(
            db,
            "admin.user.created",
            request,
            actor_user_id=actor.id,
            metadata={"target_user_id": str(user.id), "username": username, "role": "ADMIN_GOVERNMENT"},
        )
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A user with this username already exists") from None
    return AdminUserItem(
        id=user.id,
        username=user.username,
        roles=["ADMIN_GOVERNMENT"],
        account_status="ACTIVE",
        registration_date=user.created_at,
    )


@router.patch("/users/{user_id}/roles", response_model=AdminUserItem)
def update_admin_user_roles(
    user_id: UUID,
    payload: AdminUserRoleUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_government_admin)],
) -> AdminUserItem:
    role_names = set(payload.role_names)
    if len(role_names) != 1:
        raise HTTPException(status_code=422, detail="Assign exactly one existing role")
    role_name = next(iter(role_names))
    target = db.scalar(select(User).options(selectinload(User.roles)).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    target_role_names = {role.name for role in target.roles}
    if target.username in PROTECTED_SUPER_ADMIN_USERNAMES and role_name != "ADMIN_GOVERNMENT":
        raise HTTPException(status_code=403, detail="The existing super administrator role cannot be changed")
    if target.id == actor.id and role_name != "ADMIN_GOVERNMENT":
        raise HTTPException(status_code=403, detail="You cannot remove your own government role")
    if "ADMIN_GOVERNMENT" in target_role_names and role_name != "ADMIN_GOVERNMENT":
        other_active_admins = db.scalar(
            select(func.count(User.id))
            .select_from(User)
            .join(User.roles)
            .where(
                Role.name == "ADMIN_GOVERNMENT",
                User.is_active.is_(True),
                User.id != target.id,
            )
            .distinct()
        ) or 0
        if other_active_admins == 0:
            raise HTTPException(status_code=409, detail="At least one active government administrator is required")
    role = db.scalar(select(Role).where(Role.name == role_name))
    if role is None:
        raise HTTPException(status_code=409, detail="The requested role is unavailable")
    previous_roles = sorted(target_role_names)
    target.roles = [role]
    now = datetime.now(UTC)
    if role_name == "CUSTOMER":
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
            "new_roles": [role_name],
        },
    )
    db.commit()
    db.refresh(target)
    return AdminUserItem(
        id=target.id,
        username=target.username,
        roles=sorted(item.name for item in target.roles),
        account_status="ACTIVE" if target.is_active else "SUSPENDED",
        registration_date=target.created_at,
    )


@router.patch("/users/{user_id}/status", response_model=AdminUserItem)
def update_admin_user_status(
    user_id: UUID,
    payload: AdminUserStatusUpdate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_government_admin)],
) -> AdminUserItem:
    target = db.scalar(
        select(User)
        .options(selectinload(User.roles))
        .where(User.id == user_id)
    )
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    target_roles = {role.name for role in target.roles}
    if not payload.is_active:
        if target.username in PROTECTED_SUPER_ADMIN_USERNAMES:
            raise HTTPException(status_code=403, detail="The existing super administrator cannot be suspended")
        if target.id == actor.id:
            raise HTTPException(status_code=403, detail="You cannot suspend your own account")
        if "ADMIN_GOVERNMENT" in target_roles:
            other_active_admins = db.scalar(
                select(func.count(User.id))
                .select_from(User)
                .join(User.roles)
                .where(
                    Role.name == "ADMIN_GOVERNMENT",
                    User.is_active.is_(True),
                    User.id != target.id,
                )
                .distinct()
            ) or 0
            if other_active_admins == 0:
                raise HTTPException(status_code=409, detail="At least one active government administrator is required")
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
        roles=sorted(role.name for role in target.roles),
        account_status="ACTIVE" if target.is_active else "SUSPENDED",
        registration_date=target.created_at,
    )
