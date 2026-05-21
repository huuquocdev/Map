import os
import re
import secrets
import sys
import unicodedata
from functools import wraps
from urllib.parse import quote, urljoin, urlparse

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from sqlalchemy import text
from werkzeug.middleware.proxy_fix import ProxyFix

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

from data import CHECKLIST_ITEMS, GROUPS, POPULAR_NEEDS, START_POINTS, UNIT_SEEDS
from models import SearchLog, Unit, User, db


DEFAULT_ADMIN_EMAIL = "admin@hcmussh.edu.vn"
DEFAULT_ADMIN_PASSWORD = "admin123"
CAMPUS_GOOGLE_QUERY = (
    "Trường Đại học Khoa học Xã hội và Nhân văn, "
    "10-12 Đinh Tiên Hoàng, Bến Nghé, Quận 1, Thành phố Hồ Chí Minh"
)
CAMPUS_GEO_BOUNDS = {
    "north": float(os.getenv("CAMPUS_NORTH_LAT", "10.78690")),
    "south": float(os.getenv("CAMPUS_SOUTH_LAT", "10.78380")),
    "west": float(os.getenv("CAMPUS_WEST_LNG", "106.70000")),
    "east": float(os.getenv("CAMPUS_EAST_LNG", "106.70425")),
}


def create_app():
    if load_dotenv:
        load_dotenv()

    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-secret-key")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL", "sqlite:///campus_guide.db"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

    db.init_app(app)

    login_manager = LoginManager(app)
    login_manager.login_view = "admin_login"
    login_manager.login_message = "Vui lòng đăng nhập để tiếp tục."
    login_manager.login_message_category = "warning"

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @app.context_processor
    def inject_globals():
        return {
            "csrf_token": get_csrf_token,
            "groups": GROUPS,
            "start_points": START_POINTS,
            "popular_needs": POPULAR_NEEDS,
            "campus_plan_pdf_url": url_for(
                "static", filename="docs/bando-dth1.pdf"
            ),
            "google_maps_embed_url": (
                "https://www.google.com/maps?q="
                + quote(CAMPUS_GOOGLE_QUERY)
                + "&output=embed"
            ),
            "google_maps_open_url": (
                "https://www.google.com/maps/search/?api=1&query="
                + quote(CAMPUS_GOOGLE_QUERY)
            ),
            "campus_google_query": CAMPUS_GOOGLE_QUERY,
            "campus_google_query_encoded": quote(CAMPUS_GOOGLE_QUERY),
        }

    @app.before_request
    def protect_post_requests():
        if request.method != "POST":
            return
        token = session.get("csrf_token")
        form_token = request.form.get("csrf_token")
        if not token or not form_token or not secrets.compare_digest(token, form_token):
            abort(400)

    @app.route("/")
    def index():
        query = request.args.get("q", "").strip()
        group = request.args.get("group", "").strip()
        units = search_units(query, group)
        if query:
            matched = units[0] if units else None
            db.session.add(
                SearchLog(query_text=query, matched_unit_id=matched.id if matched else None)
            )
            db.session.commit()

        stats = {
            "units": Unit.query.filter_by(is_active=True).count(),
            "functions": Unit.query.filter_by(group="Phòng chức năng", is_active=True).count(),
            "faculties": Unit.query.filter_by(group="Khoa đào tạo", is_active=True).count(),
            "centers": Unit.query.filter_by(group="Viện - Trung tâm - Công ty", is_active=True).count(),
        }
        return render_template(
            "index.html",
            units=units,
            stats=stats,
            query=query,
            selected_group=group,
        )

    @app.route("/units/<slug>")
    def unit_detail(slug):
        item = Unit.query.filter_by(slug=slug, is_active=True).first_or_404()
        related = find_related_units(item)
        dest_geo = map_percent_to_latlng(item.map_x, item.map_y)
        return render_template(
            "unit_detail.html",
            unit=item,
            related_units=related,
            dest_geo=dest_geo,
            campus_geo_bounds=CAMPUS_GEO_BOUNDS,
        )

    @app.route("/checklist")
    def checklist():
        return render_template("checklist.html", checklist_items=CHECKLIST_ITEMS)

    @app.route("/api/search")
    def api_search():
        query = request.args.get("q", "").strip()
        group = request.args.get("group", "").strip()
        units = search_units(query, group)[:12]
        return jsonify(
            [
                {
                    "name": unit.name,
                    "group": unit.group,
                    "locationText": unit.location_text,
                    "building": unit.building,
                    "roomNumber": unit.room_number,
                    "latitude": unit.latitude,
                    "longitude": unit.longitude,
                    "description": unit.description,
                    "url": url_for("unit_detail", slug=unit.slug),
                    "mapX": unit.map_x,
                    "mapY": unit.map_y,
                }
                for unit in units
            ]
        )

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        if current_user.is_authenticated and current_user.is_admin:
            return redirect(url_for("admin_dashboard"))

        email = normalize_email(request.form.get("email", ""))
        if request.method == "POST":
            password = request.form.get("password", "")
            user = User.query.filter_by(email=email).first()
            if not user or not user.is_admin or not user.check_password(password):
                flash("Email hoặc mật khẩu admin không đúng.", "danger")
                return render_template("admin/login.html", email=email)

            login_user(user, remember=bool(request.form.get("remember")))
            flash("Đăng nhập admin thành công.", "success")
            next_url = request.args.get("next")
            if next_url and is_safe_url(next_url):
                return redirect(next_url)
            return redirect(url_for("admin_dashboard"))

        return render_template("admin/login.html", email=email)

    @app.route("/admin/logout")
    @login_required
    def admin_logout():
        logout_user()
        flash("Bạn đã đăng xuất.", "info")
        return redirect(url_for("index"))

    @app.route("/admin")
    @admin_required
    def admin_dashboard():
        query = request.args.get("q", "").strip()
        group = request.args.get("group", "").strip()
        status = request.args.get("status", "").strip()

        all_units = Unit.query.order_by(Unit.group, Unit.order_index, Unit.name).all()
        units = filter_admin_units(all_units, query, group, status)
        stats = {
            "total": Unit.query.count(),
            "active": Unit.query.filter_by(is_active=True).count(),
            "groups": db.session.query(Unit.group).distinct().count(),
            "queries": SearchLog.query.count(),
        }
        return render_template(
            "admin/dashboard.html",
            units=units,
            stats=stats,
            filters={"q": query, "group": group, "status": status},
        )

    @app.route("/admin/units/new", methods=["GET", "POST"])
    @admin_required
    def admin_unit_new():
        form_data = empty_unit_form()
        if request.method == "POST":
            form_data = collect_unit_form()
            errors = validate_unit_form(form_data)
            if errors:
                for error in errors:
                    flash(error, "danger")
                return render_template("admin/unit_form.html", form_data=form_data, mode="new")

            item = Unit()
            update_unit(item, form_data)
            db.session.add(item)
            db.session.commit()
            flash("Đã tạo đơn vị mới.", "success")
            return redirect(url_for("admin_dashboard"))

        return render_template("admin/unit_form.html", form_data=form_data, mode="new")

    @app.route("/admin/units/<int:unit_id>/edit", methods=["GET", "POST"])
    @admin_required
    def admin_unit_edit(unit_id):
        item = db.get_or_404(Unit, unit_id)
        if request.method == "POST":
            form_data = collect_unit_form(item.id)
            errors = validate_unit_form(form_data, item.id)
            if errors:
                for error in errors:
                    flash(error, "danger")
                return render_template(
                    "admin/unit_form.html", form_data=form_data, mode="edit", unit=item
                )

            update_unit(item, form_data)
            db.session.commit()
            flash("Đã cập nhật đơn vị.", "success")
            return redirect(url_for("admin_dashboard"))

        return render_template(
            "admin/unit_form.html",
            form_data=unit_to_form(item),
            mode="edit",
            unit=item,
        )

    @app.route("/admin/units/<int:unit_id>/delete", methods=["POST"])
    @admin_required
    def admin_unit_delete(unit_id):
        item = db.get_or_404(Unit, unit_id)
        db.session.delete(item)
        db.session.commit()
        flash("Đã xóa đơn vị.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/seed-units", methods=["POST"])
    @admin_required
    def admin_seed_units():
        created, updated = upsert_seed_units()
        flash(
            f"Đã tự động submit dữ liệu mẫu: tạo mới {created}, cập nhật {updated} đơn vị.",
            "success",
        )
        return redirect(url_for("admin_dashboard"))

    with app.app_context():
        db.create_all()
        ensure_unit_schema()
        backfill_unit_location_details()
        ensure_admin_user()
        seed_units()

    return app


def get_csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_hex(16)
        session["csrf_token"] = token
    return token


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("admin_login", next=request.full_path))
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def ensure_admin_user():
    email = normalize_email(os.getenv("ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL))
    password = os.getenv("ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD)
    admin = User.query.filter_by(email=email).first()
    if admin:
        if not admin.is_admin:
            admin.is_admin = True
            db.session.commit()
        return

    admin = User(name="Quản trị viên", email=email, is_admin=True)
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()


def seed_units():
    if Unit.query.count() > 0:
        return
    for data in UNIT_SEEDS:
        db.session.add(Unit(**data))
    db.session.commit()


def ensure_unit_schema():
    columns = {
        row[1]
        for row in db.session.execute(text("PRAGMA table_info(units)")).fetchall()
    }
    if "building" not in columns:
        db.session.execute(
            text("ALTER TABLE units ADD COLUMN building VARCHAR(120) NOT NULL DEFAULT ''")
        )
    if "room_number" not in columns:
        db.session.execute(
            text("ALTER TABLE units ADD COLUMN room_number VARCHAR(80) NOT NULL DEFAULT ''")
        )
    if "latitude" not in columns:
        db.session.execute(text("ALTER TABLE units ADD COLUMN latitude FLOAT"))
    if "longitude" not in columns:
        db.session.execute(text("ALTER TABLE units ADD COLUMN longitude FLOAT"))
    db.session.commit()


def backfill_unit_location_details():
    changed = False
    for item in Unit.query.all():
        if not item.building:
            item.building = infer_building(item.location_text)
            changed = True
        if not item.room_number:
            item.room_number = "Đang cập nhật"
            changed = True
    if changed:
        db.session.commit()


def infer_building(location_text):
    location_text = (location_text or "").strip()
    if not location_text:
        return "Đang cập nhật"
    return location_text.split(",")[0].split(" - ")[0].strip() or "Đang cập nhật"


def map_percent_to_latlng(x, y):
    x = max(0, min(100, float(x or 0)))
    y = max(0, min(100, float(y or 0)))
    lat = CAMPUS_GEO_BOUNDS["north"] - (
        y / 100 * (CAMPUS_GEO_BOUNDS["north"] - CAMPUS_GEO_BOUNDS["south"])
    )
    lng = CAMPUS_GEO_BOUNDS["west"] + (
        x / 100 * (CAMPUS_GEO_BOUNDS["east"] - CAMPUS_GEO_BOUNDS["west"])
    )
    return {"lat": round(lat, 7), "lng": round(lng, 7)}


def upsert_seed_units():
    created = 0
    updated = 0
    for data in UNIT_SEEDS:
        item = Unit.query.filter_by(slug=data["slug"]).first()
        if item:
            for key, value in data.items():
                if key in {"building", "room_number"} and "cập nhật" in str(value).lower():
                    current_value = getattr(item, key, "")
                    if current_value and current_value != "Đang cập nhật":
                        continue
                if key in {"latitude", "longitude"} and value is None:
                    continue
                setattr(item, key, value)
            updated += 1
        else:
            db.session.add(Unit(**data))
            created += 1
    db.session.commit()
    return created, updated


def normalize_email(value):
    return (value or "").strip().lower()


def normalize_text(value):
    value = value or ""
    value = unicodedata.normalize("NFD", value)
    value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    return value.lower()


def slugify(value):
    normalized = normalize_text(value)
    normalized = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
    return normalized or secrets.token_hex(4)


def search_units(query="", group=""):
    units = Unit.query.filter_by(is_active=True).order_by(Unit.order_index, Unit.name).all()
    if group:
        units = [unit for unit in units if unit.group == group]
    if not query:
        return units

    needle = normalize_text(query)
    tokens = [token for token in re.split(r"\s+", needle) if token]
    scored = []
    for item in units:
        haystack = normalize_text(
            " ".join(
                [
                    item.name,
                    item.group,
                    item.location_text,
                    item.building,
                    item.room_number,
                    item.description,
                    item.use_for,
                    item.when_to_go,
                    item.tips,
                    item.keywords,
                ]
            )
        )
        score = 0
        if needle in haystack:
            score += 20
        score += sum(4 for token in tokens if token in haystack)
        if normalize_text(item.name).startswith(needle):
            score += 10
        if score:
            scored.append((score, item.order_index, item.name, item))

    scored.sort(key=lambda row: (-row[0], row[1], row[2]))
    return [row[3] for row in scored]


def find_related_units(item):
    keywords = item.keyword_list[:4]
    if not keywords:
        return []
    related = []
    seen = {item.id}
    for keyword in keywords:
        for unit_item in search_units(keyword):
            if unit_item.id not in seen:
                related.append(unit_item)
                seen.add(unit_item.id)
            if len(related) >= 4:
                return related
    return related


def filter_admin_units(units, query, group, status):
    if group:
        units = [unit for unit in units if unit.group == group]
    if status == "active":
        units = [unit for unit in units if unit.is_active]
    elif status == "inactive":
        units = [unit for unit in units if not unit.is_active]
    if query:
        needle = normalize_text(query)
        units = [
            unit
            for unit in units
            if needle
            in normalize_text(
                " ".join(
                    [
                        unit.name,
                        unit.group,
                        unit.location_text,
                        unit.building,
                        unit.room_number,
                        unit.description,
                        unit.keywords,
                    ]
                )
            )
        ]
    return units


def empty_unit_form():
    return {
        "name": "",
        "group": GROUPS[1],
        "location_text": "Đang cập nhật",
        "building": "Đang cập nhật",
        "room_number": "Đang cập nhật",
        "latitude": "",
        "longitude": "",
        "map_x": 50,
        "map_y": 50,
        "description": "",
        "use_for": "",
        "when_to_go": "",
        "tips": "",
        "keywords": "",
        "faq": "",
        "order_index": 100,
        "is_active": True,
    }


def collect_unit_form(unit_id=None):
    raw_name = request.form.get("name", "").strip()
    return {
        "id": unit_id,
        "name": raw_name,
        "slug": request.form.get("slug", "").strip() or slugify(raw_name),
        "group": request.form.get("group", "").strip(),
        "location_text": request.form.get("location_text", "").strip(),
        "building": request.form.get("building", "").strip(),
        "room_number": request.form.get("room_number", "").strip(),
        "latitude": parse_float_or_none(request.form.get("latitude")),
        "longitude": parse_float_or_none(request.form.get("longitude")),
        "map_x": parse_int(request.form.get("map_x"), 50),
        "map_y": parse_int(request.form.get("map_y"), 50),
        "description": request.form.get("description", "").strip(),
        "use_for": request.form.get("use_for", "").strip(),
        "when_to_go": request.form.get("when_to_go", "").strip(),
        "tips": request.form.get("tips", "").strip(),
        "keywords": request.form.get("keywords", "").strip(),
        "faq": request.form.get("faq", "").strip(),
        "order_index": parse_int(request.form.get("order_index"), 100),
        "is_active": bool(request.form.get("is_active")),
    }


def validate_unit_form(form_data, unit_id=None):
    errors = []
    required_fields = {
        "name": "Tên đơn vị",
        "group": "Nhóm đơn vị",
        "location_text": "Vị trí",
        "building": "Tòa nhà/khu",
        "room_number": "Số phòng",
        "description": "Mô tả",
    }
    for field, label in required_fields.items():
        if not form_data.get(field):
            errors.append(f"{label} không được để trống.")

    if form_data["group"] not in GROUPS:
        errors.append("Nhóm đơn vị không hợp lệ.")
    if not 0 <= int(form_data["map_x"]) <= 100 or not 0 <= int(form_data["map_y"]) <= 100:
        errors.append("Tọa độ bản đồ phải nằm trong khoảng 0 đến 100.")

    existing = Unit.query.filter_by(slug=form_data["slug"]).first()
    if existing and existing.id != unit_id:
        errors.append("Slug đã tồn tại. Hãy đổi tên hoặc nhập slug khác.")
    return errors


def update_unit(item, form_data):
    for field in [
        "slug",
        "name",
        "group",
        "location_text",
        "building",
        "room_number",
        "latitude",
        "longitude",
        "map_x",
        "map_y",
        "description",
        "use_for",
        "when_to_go",
        "tips",
        "keywords",
        "faq",
        "order_index",
        "is_active",
    ]:
        setattr(item, field, form_data[field])


def unit_to_form(item):
    return {
        "name": item.name,
        "slug": item.slug,
        "group": item.group,
        "location_text": item.location_text,
        "building": item.building,
        "room_number": item.room_number,
        "latitude": "" if item.latitude is None else item.latitude,
        "longitude": "" if item.longitude is None else item.longitude,
        "map_x": item.map_x,
        "map_y": item.map_y,
        "description": item.description,
        "use_for": item.use_for,
        "when_to_go": item.when_to_go,
        "tips": item.tips,
        "keywords": item.keywords,
        "faq": item.faq,
        "order_index": item.order_index,
        "is_active": item.is_active,
    }


def parse_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def parse_float_or_none(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def is_safe_url(target):
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


app = create_app()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5006"))
    app.run(host="127.0.0.1", port=port, debug=True)
