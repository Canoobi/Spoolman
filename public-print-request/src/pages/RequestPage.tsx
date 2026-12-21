import {useEffect, useState} from "react";
import {Alert, Button, Divider, Space, Typography} from "antd";
import {Link} from "react-router-dom";
import axios from "axios";
import {AppLayout} from "../components/AppLayout";
import {PageCard} from "../components/PageCard";
import {RequestFiles} from "../components/RequestFiles";
import {RequestForm} from "../components/RequestForm";
import {createPrintRequest, getFormData} from "../api/printRequest";
import type {
    PublicFormDataResponse,
    PublicCostCalculationListItem,
    PublicPrintRequestListItem,
    PublicPrintRequestPayload,
    PublicPrintRequestResponse,
} from "../types/api";
import {buildLoginUrl, buildStatusUrl, formatDateTime} from "../utils/format";

function formatCurrency(value?: number | null, currency?: string | null): string {
    if (value == null) return "Noch nicht verfügbar";

    try {
        return new Intl.NumberFormat("de-DE", {
            style: "currency",
            currency: currency || "EUR",
        }).format(value);
    } catch {
        return `${value.toFixed(2)} ${currency || ""}`.trim();
    }
}

function buildListItemFromRequest(request: PublicPrintRequestResponse): PublicPrintRequestListItem {
    return {
        public_id: request.public_id,
        title: request.title,
        status: request.status,
        created_at: request.created_at,
        updated_at: request.updated_at,
        wanted_date: request.wanted_date,
        final_price: request.cost_calculation?.final_price ?? null,
        currency: request.cost_calculation?.currency ?? null,
    };
}

function getBillingItemLabel(item: PublicCostCalculationListItem): string {
    return item.item_names?.trim() || item.title;
}

export function RequestPage() {
    const [formData, setFormData] = useState<PublicFormDataResponse | null>(null);
    const [loading, setLoading] = useState(true);
    const [submitLoading, setSubmitLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [createdRequest, setCreatedRequest] =
        useState<PublicPrintRequestResponse | null>(null);

    useEffect(() => {
        const run = async () => {
            setLoading(true);
            setError(null);

            try {
                const data = await getFormData();
                setFormData(data);
            } catch (err) {
                if (axios.isAxiosError(err) && err.response?.status === 401) {
                    setError("Nicht angemeldet. Bitte zuerst Passwort eingeben.");
                } else {
                    setError("Formulardaten konnten nicht geladen werden.");
                }
            } finally {
                setLoading(false);
            }
        };

        void run();
    }, []);

    const handleSubmit = async (payload: PublicPrintRequestPayload) => {
        setSubmitLoading(true);
        setError(null);

        try {
            const result = await createPrintRequest(payload);
            setCreatedRequest(result);
            setFormData((previous) => {
                if (!previous || !previous.session.requester_name_locked) {
                    return previous;
                }

                return {
                    ...previous,
                    active_requests: [
                        buildListItemFromRequest(result),
                        ...previous.active_requests.filter((item) => item.public_id !== result.public_id),
                    ],
                };
            });
            window.scrollTo({top: 0, behavior: "smooth"});
        } catch (err) {
            if (axios.isAxiosError(err)) {
                const detail =
                    typeof err.response?.data?.detail === "string"
                        ? err.response?.data?.detail
                        : null;

                if (err.response?.status === 401) {
                    setError("Sitzung ungültig. Bitte erneut anmelden.");
                } else {
                    setError(detail ?? "Auftrag konnte nicht erstellt werden.");
                }
            } else {
                setError("Auftrag konnte nicht erstellt werden.");
            }
        } finally {
            setSubmitLoading(false);
        }
    };

    return (
        <AppLayout
            title="3D-Druckauftrag einreichen"
            subtitle="Fülle das Formular vollständig aus. Nach erfolgreicher Erstellung erhältst du einen individuellen Statuslink und kannst Dateien anhängen."
        >
            <Space direction="vertical" size={16} style={{width: "100%"}}>
                {createdRequest && (
                    <PageCard title="Auftrag erfolgreich erstellt">
                        <Typography.Paragraph>
                            Dein Auftrag wurde gespeichert. Hier kannst du noch Dateien anhängen, zum Beispiel das
                            Modell. Auf der Statusseite geht das auch später.
                        </Typography.Paragraph>

                        <div style={{marginBottom: 16}}>
                            <RequestFiles request={createdRequest} editable onChange={setCreatedRequest}/>
                        </div>

                        <div className="success-link-box">
                            <Typography.Text strong>Statuslink:</Typography.Text>
                            <div style={{marginTop: 8, wordBreak: "break-all"}}>
                                <a
                                    href={buildStatusUrl(createdRequest.public_id)}
                                    target="_blank"
                                    rel="noreferrer"
                                >
                                    {buildStatusUrl(createdRequest.public_id)}
                                </a>
                            </div>
                        </div>

                        <div style={{marginTop: 16}}>
                            <Link to={`/request/status/${createdRequest.public_id}`}>
                                <Button type="primary">Zur Statusseite</Button>
                            </Link>
                        </div>
                    </PageCard>
                )}

                {loading && <Alert type="info" showIcon message="Formulardaten werden geladen ..."/>}

                {!loading && error && !formData && (
                    <Alert
                        type="error"
                        showIcon
                        message={error}
                        action={
                            error.includes("Nicht angemeldet") ? (
                                <Link to={buildLoginUrl()}>
                                    <Button type="primary" size="small">
                                        Zur Anmeldung
                                    </Button>
                                </Link>
                            ) : undefined
                        }
                    />
                )}

                {!loading && formData?.session.requester_name_locked && (
                    <PageCard title="Deine offenen Aufträge">
                        {formData.active_requests.length > 0 ? (
                            <Space direction="vertical" size={12} style={{width: "100%"}}>
                                {formData.active_requests.map((request) => (
                                    <div key={request.public_id}>
                                        <Typography.Text strong>{request.title}</Typography.Text>
                                        <div>Status: {request.status}</div>
                                        <div>Erstellt: {formatDateTime(request.created_at)}</div>
                                        <div>Letztes Update: {formatDateTime(request.updated_at)}</div>
                                        <div>Gesamtpreis: {formatCurrency(request.final_price, request.currency)}</div>
                                        <div style={{marginTop: 8}}>
                                            <Link to={buildStatusUrl(request.public_id)}>
                                                <Button type="primary" size="small">Tracking-Link</Button>
                                            </Link>
                                        </div>
                                        <Divider style={{margin: "12px 0"}}/>
                                    </div>
                                ))}
                            </Space>
                        ) : (
                            <Alert
                                type="info"
                                showIcon
                                message="Aktuell sind keine offenen Aufträge für dein Benutzerkonto vorhanden."
                            />
                        )}
                    </PageCard>
                )}

                {!loading && formData?.session.requester_name_locked && (
                    <PageCard title="Zahlungen & Rechnungen">
                        <Space direction="vertical" size={12} style={{width: "100%"}}>
                            <Typography.Text strong>
                                Offener Gesamtbetrag: {formatCurrency(formData.outstanding_balance, formData.outstanding_currency)}
                            </Typography.Text>

                            {formData.billing_items.length > 0 ? (
                                <>
                                    {formData.billing_items.map((item) => (
                                        <div key={item.cost_calculation_id}>
                                            <Typography.Text strong>{getBillingItemLabel(item)}</Typography.Text>
                                            {item.item_names && item.item_names !== item.title && (
                                                <div>Auftrag: {item.title}</div>
                                            )}
                                            <div>Rechnungsdatum: {formatDateTime(item.created)}</div>
                                            <div>Summe: {formatCurrency(item.final_price, item.currency)}</div>
                                            <div>Status: {item.paid ? "Bezahlt" : "Offen"}</div>
                                            <div style={{marginTop: 8}}>
                                                <Link to={`/request/status/${item.public_id}/invoice`}>
                                                    <Button type="primary" size="small">Zur Rechnung</Button>
                                                </Link>
                                            </div>
                                            <Divider style={{margin: "12px 0"}}/>
                                        </div>
                                    ))}
                                </>
                            ) : (
                                <Alert
                                    type="info"
                                    showIcon
                                    message="Aktuell liegen noch keine Kostenberechnungen für dein Benutzerkonto vor."
                                />
                            )}
                        </Space>
                    </PageCard>
                )}


                {!loading && formData && (
                    <RequestForm
                        key={createdRequest?.public_id}
                        formData={formData}
                        submitText="Auftrag absenden"
                        loading={submitLoading}
                        error={error}
                        onSubmit={handleSubmit}
                    />
                )}
            </Space>
        </AppLayout>
    );
}
