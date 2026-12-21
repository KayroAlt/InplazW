"""Commercial dashboard aggregations based on unique commercial requests."""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.db.models import Prefetch
from django.utils import timezone

from apps.comercial.models import (
    Comunicacion,
    Cotizacion,
    CotizacionVersion,
    SolicitudComercial,
)
from apps.viabilidad.models import EvaluacionComercial


ZERO = Decimal("0.00")
FINAL_CLASSIFICATIONS = {"aceptada", "rechazada", "cerrada_sin_respuesta"}
CLASSIFICATION_LABELS = {
    "recibida": "Recibidas",
    "abierta": "Abiertas",
    "aceptada": "Aceptadas",
    "rechazada": "Rechazadas",
    "cerrada_sin_respuesta": "Cerradas sin respuesta",
    "descartada_viabilidad": "Descartes por viabilidad",
}


def _date_param(params, key):
    raw = params.get(key)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{key}: use una fecha válida con formato AAAA-MM-DD.")


def _in_period(value, start, end):
    if value is None:
        return start is None and end is None
    value_date = timezone.localtime(value).date() if hasattr(value, "date") and timezone.is_aware(value) else (value.date() if hasattr(value, "date") else value)
    return (start is None or value_date >= start) and (end is None or value_date <= end)


def _month(value):
    return value.strftime("%Y-%m") if value else None


def _decimal(value):
    try:
        return Decimal(value or 0)
    except (TypeError, ValueError):
        return ZERO


def _bob_amount(version, inconsistencies):
    if version is None or version.moneda != CotizacionVersion.Moneda.BOB:
        return ZERO
    amount = _decimal(version.precio_total)
    return amount if amount >= ZERO else ZERO


def _classify_request(solicitud, quotes, communications, evaluations):
    """Classify one request; return a category, its event date and source events."""
    state = solicitud.estado
    if state == SolicitudComercial.Estado.CANCELADA:
        return "cancelada", None, [], None

    versions_by_id = {
        version.id: version
        for quote in quotes
        for version in quote.versiones.all()
    }
    acceptance_by_quote = {}
    rejection_events = []
    closure_events = []
    for event in communications:
        version = versions_by_id.get(event.cotizacion_version_id)
        if not version:
            if event.evento_oferta == Comunicacion.EventoOferta.CIERRE:
                closure_events.append(event)
            continue
        if event.evento_oferta == Comunicacion.EventoOferta.ACEPTACION:
            if version.estado != CotizacionVersion.Estado.ACEPTADA:
                continue
            previous = acceptance_by_quote.get(version.cotizacion_id)
            if previous is None or (event.created_at, event.id) > (previous.created_at, previous.id):
                acceptance_by_quote[version.cotizacion_id] = event
        elif event.evento_oferta == Comunicacion.EventoOferta.RECHAZO:
            rejection_events.append(event)
        elif event.evento_oferta == Comunicacion.EventoOferta.CIERRE:
            closure_events.append(event)

    accepted_events = list(acceptance_by_quote.values())
    accepted_events.sort(key=lambda event: (event.created_at, event.id))
    if accepted_events or state == SolicitudComercial.Estado.CONVERTIDA:
        # A valid acceptance wins at request level. Distinct accepted quotes
        # remain available for amount calculations, one amount per quote.
        last_acceptance = max(accepted_events, key=lambda event: (event.created_at, event.id), default=None)
        return "aceptada", last_acceptance.created_at if last_acceptance else None, accepted_events, None

    terminal_version_ids = {event.cotizacion_version_id for event in [*rejection_events, *closure_events]}
    open_quotes = []
    for quote in quotes:
        versions = list(quote.versiones.all())
        latest = max(versions, key=lambda item: (item.version, item.id), default=None)
        if quote.estado in {Cotizacion.Estado.BORRADOR, Cotizacion.Estado.ACTIVA} and latest and latest.id not in terminal_version_ids and latest.estado in {
            CotizacionVersion.Estado.BORRADOR,
            CotizacionVersion.Estado.ENVIADA,
        }:
            open_quotes.append(quote)

    if open_quotes:
        return "abierta", solicitud.created_at, [], None

    rejection_by_quote = {}
    closure_by_quote = {}
    for event in rejection_events:
        previous = rejection_by_quote.get(event.cotizacion_version.cotizacion_id)
        if previous is None or (event.created_at, event.id) > (previous.created_at, previous.id):
            rejection_by_quote[event.cotizacion_version.cotizacion_id] = event
    for event in closure_events:
        if event.cotizacion_version_id:
            previous = closure_by_quote.get(event.cotizacion_version.cotizacion_id)
            if previous is None or (event.created_at, event.id) > (previous.created_at, previous.id):
                closure_by_quote[event.cotizacion_version.cotizacion_id] = event

    terminal_events = [*rejection_by_quote.values(), *closure_by_quote.values()]
    terminal_events.extend(event for event in closure_events if event.cotizacion_version_id is None)
    if terminal_events:
        latest_terminal = max(terminal_events, key=lambda event: (event.created_at, event.id))
        if latest_terminal.evento_oferta == Comunicacion.EventoOferta.RECHAZO:
            return "rechazada", latest_terminal.created_at, [], latest_terminal
        return "cerrada_sin_respuesta", latest_terminal.created_at, [], latest_terminal

    if state in {
        SolicitudComercial.Estado.EN_NEGOCIACION,
        SolicitudComercial.Estado.EN_VIABILIDAD,
        SolicitudComercial.Estado.APROBADA,
        SolicitudComercial.Estado.ESPERANDO_RESPUESTA,
        SolicitudComercial.Estado.VENCIDA,
    }:
        return "abierta", solicitud.created_at, [], None

    # A rejection by internal commercial/technical viability is not a client
    # rejection. Resolve it through the existing evaluation relation.
    latest_evaluation = max(evaluations, key=lambda item: (item.fecha, item.id), default=None)
    if (
        state == SolicitudComercial.Estado.RECHAZADA
        and latest_evaluation
        and (latest_evaluation.resultado or "").strip().casefold() in {"rechazado", "rechazada", "no_viable"}
    ):
        return "descartada_viabilidad", latest_evaluation.fecha, [], None

    if state == SolicitudComercial.Estado.CERRADA_SIN_RESPUESTA:
        # Legacy closures lack an event timestamp. Keep the status visible in
        # unfiltered counts, but do not fabricate a date for filtered series.
        return "cerrada_sin_respuesta", None, [], None
    if state == SolicitudComercial.Estado.RECHAZADA:
        # Legacy status without a customer rejection event/evaluation is a
        # data-quality case, not a client rejection inferred from updated_at.
        return "inconsistente", None, [], None
    if state == SolicitudComercial.Estado.CONFIRMADA:
        return "inconsistente", None, accepted_events, None
    if state == SolicitudComercial.Estado.RECIBIDA and not quotes:
        return "recibida", solicitud.created_at, [], None
    if state == SolicitudComercial.Estado.RECIBIDA:
        return ("abierta", solicitud.created_at, [], None) if quotes else ("recibida", solicitud.created_at, [], None)
    return "inconsistente", None, [], None


def obtener_dashboard_comercial(params):
    """Return filtered dashboard metrics without multiplying requests/offers."""
    desde = _date_param(params, "desde")
    hasta = _date_param(params, "hasta")
    if desde and hasta and desde > hasta:
        raise ValueError("La fecha final debe ser igual o posterior a la inicial.")

    moneda = params.get("moneda") or ""
    if moneda and moneda not in {value for value, _ in CotizacionVersion.Moneda.choices}:
        raise ValueError("moneda: seleccione BOB o USD.")
    ejecutivo = params.get("ejecutivo") or ""
    if ejecutivo:
        try:
            ejecutivo = int(ejecutivo)
            if ejecutivo < 1:
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("ejecutivo: indique un identificador válido.")

    solicitud_ids = params.get("solicitud_ids") or ""
    if solicitud_ids:
        try:
            solicitud_ids = list(dict.fromkeys(
                int(value.strip()) for value in solicitud_ids.split(",")
            ))
            if any(value < 1 for value in solicitud_ids):
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("solicitud_ids: indique identificadores válidos separados por comas.")

    allowed_states = set(CLASSIFICATION_LABELS) | {"todos"}
    estado = (params.get("estado") or "todos").strip().lower()
    if estado not in allowed_states:
        raise ValueError("estado: seleccione un estado del dashboard válido.")

    query = SolicitudComercial.objects.select_related(
        "cuenta_comercial", "cuenta_comercial__ejecutivo_asignado"
    ).prefetch_related(
        Prefetch(
            "cotizaciones",
            queryset=Cotizacion.objects.prefetch_related(
                Prefetch("versiones", queryset=CotizacionVersion.objects.order_by("version", "id"))
            ).order_by("fecha_emision", "id"),
        ),
        Prefetch(
            "comunicaciones",
            queryset=Comunicacion.objects.select_related("cotizacion_version__cotizacion").order_by("created_at", "id"),
        ),
        "especificaciones_producto__versiones__evaluaciones_comerciales",
        "especificaciones_producto__evaluaciones_comerciales_legacy",
    )
    if ejecutivo:
        query = query.filter(cuenta_comercial__ejecutivo_asignado_id=ejecutivo)
    if solicitud_ids:
        query = query.filter(pk__in=solicitud_ids)

    classified = []
    inconsistencies = {
        "rechazada_sin_evento": 0,
        "confirmada_sin_evento": 0,
        "cierre_sin_evento": 0,
        "convertida_sin_evento": 0,
        "estado_contradictorio": 0,
        "importes_bob_negativos": 0,
    }
    for solicitud in query.iterator(chunk_size=500):
        quotes = list(solicitud.cotizaciones.all())
        communications = list(solicitud.comunicaciones.all())
        evaluations = []
        for spec in solicitud.especificaciones_producto.all():
            evaluations.extend(spec.evaluaciones_comerciales_legacy.all())
            for spec_version in spec.versiones.all():
                evaluations.extend(spec_version.evaluaciones_comerciales.all())
        category, event_date, accepted_events, terminal_event = _classify_request(
            solicitud, quotes, communications, evaluations
        )
        if estado != "todos" and category != estado:
            continue
        if not _in_period(event_date, desde, hasta):
            # Requests without a persisted decision event remain visible only
            # when no date range was requested; no updated_at fallback.
            if desde or hasta:
                continue
        if category == "inconsistente":
            key = "confirmada_sin_evento" if solicitud.estado == SolicitudComercial.Estado.CONFIRMADA else "rechazada_sin_evento"
            inconsistencies[key] += 1
        elif category == "cerrada_sin_respuesta" and terminal_event is None:
            inconsistencies["cierre_sin_evento"] += 1
        elif category == "aceptada" and solicitud.estado == SolicitudComercial.Estado.CONVERTIDA and not accepted_events:
            inconsistencies["convertida_sin_evento"] += 1
        expected_states = {
            "recibida": {SolicitudComercial.Estado.RECIBIDA},
            "abierta": {
                SolicitudComercial.Estado.EN_NEGOCIACION,
                SolicitudComercial.Estado.EN_VIABILIDAD,
                SolicitudComercial.Estado.APROBADA,
                SolicitudComercial.Estado.ESPERANDO_RESPUESTA,
                SolicitudComercial.Estado.VENCIDA,
                SolicitudComercial.Estado.RECIBIDA,
            },
            "aceptada": {SolicitudComercial.Estado.CONFIRMADA, SolicitudComercial.Estado.CONVERTIDA},
            "rechazada": {SolicitudComercial.Estado.RECHAZADA},
            "cerrada_sin_respuesta": {SolicitudComercial.Estado.CERRADA_SIN_RESPUESTA},
            "descartada_viabilidad": {SolicitudComercial.Estado.RECHAZADA},
        }
        if category in expected_states and solicitud.estado not in expected_states[category]:
            inconsistencies["estado_contradictorio"] += 1
        classified.append({
            "solicitud": solicitud,
            "categoria": category,
            "fecha": event_date,
            "ofertas_aceptadas": accepted_events,
            "evento_terminal": terminal_event,
            "cotizaciones": quotes,
            "comunicaciones": communications,
            "evaluaciones": evaluations,
        })

    counts = defaultdict(int)
    amounts = defaultdict(lambda: ZERO)
    accepted_offer_count = 0
    accepted_periods = defaultdict(lambda: defaultdict(lambda: ZERO))
    executive_amounts = defaultdict(lambda: defaultdict(lambda: ZERO))
    executive_names = {}
    reasons = defaultdict(int)
    economic = defaultdict(lambda: ZERO)
    opportunities_not_concreted = defaultdict(lambda: {"cantidad": 0, "importe": ZERO})
    quote_totals = {"accepted_count": 0, "rejected_count": 0, "closed_count": 0,
                    "accepted_amount": ZERO, "rejected_amount": ZERO, "closed_amount": ZERO}
    days_by_opportunity = []
    versions_by_opportunity = []
    series = defaultdict(lambda: defaultdict(int))

    negative_version_ids = set()
    for row in classified:
        category = row["categoria"]
        if category in counts:
            counts[category] += 1
        elif category in CLASSIFICATION_LABELS:
            counts[category] += 1

        request = row["solicitud"]

        # Resolve one commercial outcome per quote from its persisted event stream.
        events_by_quote = defaultdict(list)
        versions_by_id = {}
        for quote in row["cotizaciones"]:
            for version in quote.versiones.all():
                versions_by_id[version.id] = version
                if (version.moneda == CotizacionVersion.Moneda.BOB
                        and _decimal(version.precio_total) < ZERO
                        and version.id not in negative_version_ids):
                    negative_version_ids.add(version.id)
                    inconsistencies["importes_bob_negativos"] += 1
        for event in row["comunicaciones"]:
            version = versions_by_id.get(event.cotizacion_version_id)
            if version:
                events_by_quote[version.cotizacion_id].append(event)

        for quote in row["cotizaciones"]:
            events = events_by_quote[quote.id]
            sends = sorted(
                (event for event in events if event.evento_oferta == Comunicacion.EventoOferta.ENVIO),
                key=lambda event: (event.created_at, event.id),
            )
            latest_sent_event = sends[-1] if sends else None
            latest_sent_version = versions_by_id.get(latest_sent_event.cotizacion_version_id) if latest_sent_event else None
            if latest_sent_version:
                economic["ofertados"] += _bob_amount(latest_sent_version, inconsistencies)

            valid_terminals = []
            for event in events:
                version = versions_by_id.get(event.cotizacion_version_id)
                if event.evento_oferta == Comunicacion.EventoOferta.ACEPTACION and version and version.estado == CotizacionVersion.Estado.ACEPTADA:
                    valid_terminals.append((event, "aceptada", version))
                elif event.evento_oferta == Comunicacion.EventoOferta.RECHAZO and version and version.estado == CotizacionVersion.Estado.RECHAZADA:
                    valid_terminals.append((event, "rechazada", version))
                elif event.evento_oferta in {Comunicacion.EventoOferta.ACEPTACION, Comunicacion.EventoOferta.RECHAZO}:
                    inconsistencies["estado_contradictorio"] += 1

            if (latest_sent_version
                    and latest_sent_version.estado in {
                        CotizacionVersion.Estado.ACEPTADA,
                        CotizacionVersion.Estado.RECHAZADA,
                    }):
                latest_version_terminal_events = [
                    event for event in events
                    if event.cotizacion_version_id == latest_sent_version.id
                    and event.evento_oferta in {
                        Comunicacion.EventoOferta.ACEPTACION,
                        Comunicacion.EventoOferta.RECHAZO,
                    }
                ]
                if not latest_version_terminal_events:
                    inconsistencies["estado_contradictorio"] += 1

            closure_events = [event for event in events if event.evento_oferta == Comunicacion.EventoOferta.CIERRE]
            for event in closure_events:
                prior_sends = [sent for sent in sends if (sent.created_at, sent.id) <= (event.created_at, event.id)]
                if not prior_sends:
                    inconsistencies["cierre_sin_evento"] += 1
                    continue
                sent_event = prior_sends[-1]
                sent_version = versions_by_id.get(sent_event.cotizacion_version_id)
                if sent_version:
                    valid_terminals.append((event, "cerrada_sin_respuesta", sent_version))

            # A valid acceptance is final for this quote; later rejection or
            # closure entries cannot revoke the accepted version.
            valid_acceptances = [item for item in valid_terminals if item[1] == "aceptada"]
            terminal = max(
                valid_acceptances or valid_terminals,
                key=lambda item: (item[0].created_at, item[0].id), default=None,
            )
            is_expired = bool(
                not terminal and latest_sent_version and quote.fecha_vencimiento
                and quote.fecha_vencimiento < timezone.localdate()
            )
            if terminal:
                event, result, version = terminal
                amount = _bob_amount(version, inconsistencies)
                if result == "aceptada":
                    economic["aceptados"] += amount
                    quote_totals["accepted_count"] += 1
                    quote_totals["accepted_amount"] += amount
                elif result == "rechazada":
                    economic["rechazados"] += amount
                    quote_totals["rejected_count"] += 1
                    quote_totals["rejected_amount"] += amount
                    reason = event.motivo_rechazo or "sin_motivo"
                    opportunities_not_concreted[reason]["cantidad"] += 1
                    opportunities_not_concreted[reason]["importe"] += amount
                else:
                    economic["cerrados_sin_respuesta"] += amount
                    quote_totals["closed_count"] += 1
                    quote_totals["closed_amount"] += amount
                    opportunities_not_concreted["cerrada_sin_respuesta"]["cantidad"] += 1
                    opportunities_not_concreted["cerrada_sin_respuesta"]["importe"] += amount
            elif is_expired:
                amount = _bob_amount(latest_sent_version, inconsistencies)
                opportunities_not_concreted["vencida"]["cantidad"] += 1
                opportunities_not_concreted["vencida"]["importe"] += amount
            elif latest_sent_version:
                if latest_sent_version.estado == CotizacionVersion.Estado.ENVIADA:
                    economic["en_negociacion"] += _bob_amount(latest_sent_version, inconsistencies)
                elif latest_sent_version.estado not in {CotizacionVersion.Estado.ACEPTADA, CotizacionVersion.Estado.RECHAZADA}:
                    inconsistencies["estado_contradictorio"] += 1

        if category in {"recibida", "abierta"}:
            series[_month(row["fecha"])][category] += 1
        elif category in FINAL_CLASSIFICATIONS and row["fecha"]:
            series[_month(row["fecha"])][category] += 1

        if category == "rechazada":
            event = row["evento_terminal"]
            reason = event.motivo_rechazo if event and event.motivo_rechazo else "sin_motivo"
            reasons[reason] += 1

        if category != "aceptada":
            continue

        accepted_events = row["ofertas_aceptadas"]
        accepted_offer_count += len(accepted_events)
        for acceptance in accepted_events:
            version = acceptance.cotizacion_version
            if version is None:
                continue
            currency = version.moneda
            amount = _decimal(version.precio_total)
            if currency == CotizacionVersion.Moneda.BOB and amount < ZERO:
                amount = ZERO
            if not moneda or currency == moneda:
                amounts[currency] += amount
                executive_id = request.cuenta_comercial.ejecutivo_asignado_id or 0
                executive_amounts[executive_id][currency] += amount
                executive = request.cuenta_comercial.ejecutivo_asignado
                executive_names[executive_id] = (
                    executive.get_full_name().strip() or executive.username
                    if executive else "Sin ejecutivo asignado"
                )
                if row["fecha"]:
                    # The business acceptance date belongs to the opportunity:
                    # latest valid acceptance across its accepted offers.
                    accepted_periods[_month(row["fecha"])][currency] += amount

            versions_by_opportunity.append(Decimal(version.version))
            sent_dates = [
                event.created_at
                for event in row["comunicaciones"]
                if event.cotizacion_version_id
                and event.cotizacion_version.cotizacion_id == version.cotizacion_id
                and event.evento_oferta == Comunicacion.EventoOferta.ENVIO
                and event.created_at <= acceptance.created_at
            ]
            if sent_dates:
                days_by_opportunity.append(Decimal(str((acceptance.created_at - min(sent_dates)).total_seconds() / 86400)))

    accepted = counts["aceptada"]
    rejected = counts["rechazada"]
    closed = counts["cerrada_sin_respuesta"]
    denominator = accepted + rejected + closed
    rate = (accepted / denominator * 100) if denominator else 0

    amount_denominator = quote_totals["accepted_amount"] + quote_totals["rejected_amount"] + quote_totals["closed_amount"]
    count_denominator = quote_totals["accepted_count"] + quote_totals["rejected_count"] + quote_totals["closed_count"]
    non_concreted_amount = sum((item["importe"] for item in opportunities_not_concreted.values()), ZERO)
    # Keep both currencies in the response; the optional currency filter only
    # limits economic indicators, never opportunity counts.
    if moneda:
        amounts = defaultdict(lambda: ZERO, {moneda: amounts[moneda]})

    return {
        "filtros": {"desde": desde.isoformat() if desde else "", "hasta": hasta.isoformat() if hasta else "", "ejecutivo": ejecutivo or "", "estado": estado, "moneda": moneda},
        "resumen": {
            "recibidas": counts["recibida"],
            "abiertas": counts["abierta"],
            "aceptadas": accepted,
            "rechazadas": rejected,
            "cerradas_sin_respuesta": closed,
            "descartadas_viabilidad": counts["descartada_viabilidad"],
            "inconsistentes": sum(inconsistencies.values()),
            "tasa_aceptacion": round(rate, 2),
        },
        "importes_aceptados": {currency: str(value) for currency, value in amounts.items()},
        "ofertas_aceptadas": accepted_offer_count,
        "importe_aceptado_por_periodo": [
            {"periodo": period, "BOB": str(values["BOB"]), "USD": str(values["USD"])}
            for period, values in sorted(accepted_periods.items())
        ],
        "importes_por_ejecutivo": [
            {"ejecutivo": user_id or None, "ejecutivo_nombre": executive_names.get(user_id, "Sin ejecutivo asignado"), "BOB": str(values["BOB"]), "USD": str(values["USD"])}
            for user_id, values in sorted(executive_amounts.items())
        ],
        "evolucion": [
            {"periodo": period, **{key: values[key] for key in ("recibida", "abierta", "aceptada", "rechazada", "cerrada_sin_respuesta")}}
            for period, values in sorted(series.items())
        ],
        "motivos_rechazo": [{"motivo": reason, "oportunidades": count} for reason, count in sorted(reasons.items(), key=lambda item: (-item[1], item[0]))],
        "rendimiento_economico": {
            "bs_ofertados": str(economic["ofertados"].quantize(Decimal("0.01"))),
            "bs_aceptados": str(economic["aceptados"].quantize(Decimal("0.01"))),
            "bs_en_negociacion": str(economic["en_negociacion"].quantize(Decimal("0.01"))),
            "bs_cerrados_sin_respuesta": str(economic["cerrados_sin_respuesta"].quantize(Decimal("0.01"))),
            "bs_rechazados": str(economic["rechazados"].quantize(Decimal("0.01"))),
        },
        "tasas_aceptacion": {
            "por_importe": round(float(quote_totals["accepted_amount"] / amount_denominator * 100), 2) if amount_denominator else 0,
            "por_numero": round(quote_totals["accepted_count"] / count_denominator * 100, 2) if count_denominator else 0,
        },
        "oportunidades_no_concretadas": [
            {"motivo": reason, "cantidad": item["cantidad"], "importe_bob": str(item["importe"].quantize(Decimal("0.01"))),
             "porcentaje": round(float(item["importe"] / non_concreted_amount * 100), 2) if non_concreted_amount else 0}
            for reason, item in sorted(opportunities_not_concreted.items())
        ],
        "dias_promedio_aceptacion": round(float(sum(days_by_opportunity) / len(days_by_opportunity)), 2) if days_by_opportunity else None,
        "versiones_promedio_hasta_aceptar": round(float(sum(versions_by_opportunity) / len(versions_by_opportunity)), 2) if versions_by_opportunity else None,
        "calidad_datos": inconsistencies,
    }
