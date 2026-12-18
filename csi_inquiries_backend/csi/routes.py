"""Просмотр и выгрузка отчётов CSI."""

from io import BytesIO

from flask import Blueprint, jsonify, request, send_file

from settings import csi_directory

from . import reports

api = Blueprint("csi", __name__, url_prefix="/api")


def report_dir():
    return csi_directory((request.args.get("tribe") or "broker").strip().lower())


@api.get("/csi-broker-report/health")
def health():
    directory = report_dir()
    names = sorted(p.name for p in directory.glob("CSI_report_*.json") if p.is_file())
    return jsonify(ok=bool(names), json_dir=str(directory), json_files=len(names), sample_files=names[:5])


@api.get("/csi-broker-report/catalog")
def catalog():
    return jsonify(success=True, triggers=reports.trigger_catalog(report_dir()))


@api.get("/csi-broker-report", defaults={"mode": "html"})
@api.get("/csi-broker-report-json", defaults={"mode": "json"})
@api.get("/csi-broker-report-view", defaults={"mode": "view"})
@api.get("/csi-broker-report-download", defaults={"mode": "download"})
def report(mode):
    trigger = request.args.get("event_type", type=int)
    period = request.args.get("period_type", "").strip()
    if not trigger or trigger < 0:
        raise ValueError("Укажите номер триггера (event_type)")
    if not period:
        raise ValueError("Не указан период (period_type)")
    paths = reports.resolve_json_paths_for_period_type(str(report_dir()), trigger, period)

    name = reports.suggested_html_filename_for_trigger_periods(trigger, paths)
    if mode == "json":
        data = reports.build_json_api_payload_for_trigger_periods(trigger, period, paths)
        return jsonify(success=True, filename=name, data=data)

    download = mode == "download" or request.args.get("download", "").lower() in {"1", "true", "yes"}
    if mode == "html":
        buffer = reports.build_html_buffer_from_json_reports(paths, trigger, embed_cover=download)
    else:
        view = reports.build_platform_csi_view_payload(trigger, paths)
        if mode == "view":
            return jsonify(success=True, filename=name, view=view)
        html = reports.build_standalone_html_from_platform_view(view, filename_title=name)
        buffer = BytesIO(html.encode("utf-8"))

    response = send_file(buffer, download_name=name, mimetype="text/html", as_attachment=download)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["X-CSI-Report-Bytes"] = str(buffer.getbuffer().nbytes)
    return response
