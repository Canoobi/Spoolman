import React, {useMemo, useState} from "react";
import {Show, useForm,} from "@refinedev/antd";
import {HttpError, useCustomMutation, useInvalidate, useShow} from "@refinedev/core";
import {Alert, Button, Card, Descriptions, Form, Input, message, Modal, Popconfirm, Select, Space, Typography,} from "antd";
import type {PrintRequestInternalPatch, PrintRequestRecord,} from "../../types/printRequest";
import {PRINT_REQUEST_STATUSES} from "../../types/printRequest";
import {formatDate, formatDateTime, renderMultilineText, renderPrintRequestStatus,} from "../../utils/printRequest";
import {externalUrl} from "../../utils/externalUrl";
import {getAPIURL} from "../../utils/url";

const {TextArea} = Input;

export const PrintRequestShow: React.FC = () => {
    const {query} = useShow<PrintRequestRecord>({
        resource: "print-request",
    });

    const record = query?.data?.data;
    const makerworldHref = record?.makerworld_url ? externalUrl(record.makerworld_url) : null;
    const invalidate = useInvalidate();

    const {mutate: customMutate, isLoading: customLoading} = useCustomMutation();

    const [rejectOpen, setRejectOpen] = useState(false);
    const [rejectionReason, setRejectionReason] = useState("");
    const [labelLoading, setLabelLoading] = useState(false);

    const {
        formProps,
        saveButtonProps,
        form,
    } = useForm<PrintRequestRecord, HttpError, PrintRequestInternalPatch>({
        resource: "print-request",
        id: record?.id,
        action: "edit",
        redirect: false,
        queryOptions: {
            enabled: !!record?.id,
        },
        onMutationSuccess: async () => {
            message.success("Änderungen gespeichert.");
            await query?.refetch();
            await invalidate({
                resource: "print-request",
                invalidates: ["list", "detail"],
            });
        },
        successNotification: () => false,
    });

    const filamentDisplay = useMemo(() => {
        if (!record?.filaments?.length) return "—";
        return record.filaments.map((f) => f.display_name).join(", ");
    }, [record]);

    const doAccept = () => {
        if (!record) return;

        customMutate(
            {
                url: `/api/v1/print-request/${record.id}/accept`,
                method: "post",
                values: {},
            },
            {
                onSuccess: async () => {
                    message.success("Auftrag angenommen.");
                    await query?.refetch();
                    await invalidate({
                        resource: "print-request",
                        invalidates: ["list", "detail"],
                    });
                },
                onError: () => {
                    message.error("Annehmen fehlgeschlagen.");
                },
            }
        );
    };

    const doReject = () => {
        if (!record) return;

        customMutate(
            {
                url: `/api/v1/print-request/${record.id}/reject`,
                method: "post",
                values: {
                    rejection_reason: rejectionReason?.trim() || null,
                },
            },
            {
                onSuccess: async () => {
                    message.success("Auftrag abgelehnt.");
                    setRejectOpen(false);
                    setRejectionReason("");
                    await query?.refetch();
                    await invalidate({
                        resource: "print-request",
                        invalidates: ["list", "detail"],
                    });
                },
                onError: () => {
                    message.error("Ablehnen fehlgeschlagen.");
                },
            }
        );
    };

    const doDeleteFile = async (fileId: number) => {
        if (!record) return;

        try {
            const response = await fetch(`${getAPIURL()}/print-request/${record.id}/files/${fileId}`, {method: "DELETE"});
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
        } catch {
            message.error("Datei konnte nicht gelöscht werden.");
        }
        await query?.refetch();
    };

    const doDownloadLabel = async () => {
        if (!record) return;

        setLabelLoading(true);
        try {
            const response = await fetch(`${getAPIURL()}/print-request/${record.id}/label`);
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
            const blob = await response.blob();
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = `request-${record.id}-label.png`;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            URL.revokeObjectURL(url);
        } catch {
            message.error("Label konnte nicht heruntergeladen werden.");
        } finally {
            setLabelLoading(false);
        }
    };

    return (
        <>
            <Show
                isLoading={query?.isLoading}
                title="Druckauftrag"
                headerButtons={() => (
                    <Space>
                        {record && (
                            <Button
                                type="primary"
                                hidden={record.status !== "Hergestellt"}
                                loading={labelLoading}
                                onClick={doDownloadLabel}
                            >
                                Label herunterladen
                            </Button>
                        )}

                        {record && (
                            <Button
                                type="primary"
                                hidden={record.status === "Angefragt" || record.status === "Abgelehnt"}
                                href={`/costing?print_request_id=${record.id}`}
                            >
                                Kostenberechnung erstellen
                            </Button>
                        )}

                        {record && (
                            <Button
                                onClick={doAccept}
                                loading={customLoading}
                                type="primary"
                                hidden={!(record.status === "Angefragt" || record.status === "In Klärung" || record.status === "Abgelehnt")}
                                disabled={!record}
                            >
                                Annehmen
                            </Button>
                        )}

                        {record && (
                            <Button
                                danger
                                onClick={() => setRejectOpen(true)}
                                loading={customLoading}
                                hidden={!(record.status === "Angefragt" || record.status === "In Klärung" || record.status === "Offen")}
                                disabled={!record}
                            >
                                Ablehnen
                            </Button>
                        )}
                    </Space>
                )}

            >
                {!record ? (
                    <Alert type="info" showIcon message="Keine Daten geladen."/>
                ) : (
                    <Space direction="vertical" size="large" style={{width: "100%"}}>
                        <Card title="Status">
                            <Descriptions bordered column={1}>
                                <Descriptions.Item label="Status">
                                    {renderPrintRequestStatus(record.status)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Erstellt am">
                                    {formatDateTime(record.created_at)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Zuletzt geändert">
                                    {formatDateTime(record.updated_at)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Angenommen am">
                                    {formatDateTime(record.accepted_at)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Abgelehnt am">
                                    {formatDateTime(record.rejected_at)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Abgeschlossen am">
                                    {formatDateTime(record.completed_at)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Ablehnungsgrund">
                                    {renderMultilineText(record.rejection_reason)}
                                </Descriptions.Item>
                            </Descriptions>
                        </Card>

                        <Card title="Auftraggeber">
                            <Descriptions bordered column={1}>
                                <Descriptions.Item label="Name">
                                    {record.requester_name}
                                </Descriptions.Item>
                                <Descriptions.Item label="Kontakt">
                                    {record.requester_contact || "—"}
                                </Descriptions.Item>
                                <Descriptions.Item label="Lieferwunsch">
                                    {record.delivery_type || "—"}
                                </Descriptions.Item>
                                <Descriptions.Item label="Lieferdetails">
                                    {renderMultilineText(record.delivery_details)}
                                </Descriptions.Item>
                            </Descriptions>
                        </Card>

                        <Card title="Auftrag">
                            <Descriptions bordered column={1}>
                                <Descriptions.Item label="Titel">
                                    <Typography.Text strong>{record.title}</Typography.Text>
                                </Descriptions.Item>
                                <Descriptions.Item label="Beschreibung">
                                    {renderMultilineText(record.description)}
                                </Descriptions.Item>
                                <Descriptions.Item label="MakerWorld Link">
                                    {makerworldHref ? (
                                        <a
                                            href={makerworldHref}
                                            target="_blank"
                                            rel="noreferrer"
                                        >
                                            {record.makerworld_url}
                                        </a>
                                    ) : (
                                        record.makerworld_url || "—"
                                    )}
                                </Descriptions.Item>
                                <Descriptions.Item label="Weitere Links">
                                    {renderMultilineText(record.additional_links_text)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Dateien">
                                    {record.files.length
                                        ? record.files.map((file) => (
                                            <div key={file.id} style={{overflowWrap: "anywhere"}}>
                                                <a href={`${getAPIURL()}/print-request/${record.id}/files/${file.id}`}>
                                                    {file.name}
                                                </a>{" "}
                                                ({(file.size / 1024 / 1024).toLocaleString("de-DE", {maximumFractionDigits: 1})} MB)
                                                <Popconfirm
                                                    title={`„${file.name}“ endgültig löschen?`}
                                                    okText="Löschen"
                                                    cancelText="Abbrechen"
                                                    onConfirm={() => doDeleteFile(file.id)}
                                                >
                                                    <Button size="small" type="link" danger>Löschen</Button>
                                                </Popconfirm>
                                            </div>
                                        ))
                                        : "—"}
                                </Descriptions.Item>
                                <Descriptions.Item label="Filamente">
                                    {filamentDisplay}
                                </Descriptions.Item>
                                <Descriptions.Item label="Anderes Filament gewünscht">
                                    {record.other_filament_requested ? "Ja" : "Nein"}
                                </Descriptions.Item>
                                <Descriptions.Item label="Beschreibung anderes Filament">
                                    {renderMultilineText(record.other_filament_description)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Farbzuweisung">
                                    {renderMultilineText(record.color_assignment)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Kommentar">
                                    {renderMultilineText(record.comment)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Gewünschter Termin">
                                    {formatDate(record.wanted_date)}
                                </Descriptions.Item>
                                <Descriptions.Item label="Priorität">
                                    {record.priority || "—"}
                                </Descriptions.Item>
                                <Descriptions.Item label="Public ID">
                                    {record.public_id}
                                </Descriptions.Item>
                                <Descriptions.Item label="Tracking-Link">
                                    <a
                                        href={`https://canoob.de/request/status/${record.public_id}`}
                                        target="_blank"
                                        rel="noreferrer"
                                    >
                                        https://canoob.de/request/status/{record.public_id}
                                    </a>
                                </Descriptions.Item>
                            </Descriptions>
                        </Card>

                        <Card title="Interne Bearbeitung">
                            <Form
                                {...formProps}
                                layout="vertical"
                                initialValues={{
                                    status: record.status,
                                    internal_notes: record.internal_notes,
                                    rejection_reason: record.rejection_reason,
                                }}
                            >
                                <Form.Item label="Status" name="status">
                                    <Select
                                        options={PRINT_REQUEST_STATUSES.map((status) => ({
                                            label: status,
                                            value: status,
                                        }))}
                                    />
                                </Form.Item>

                                <Form.Item label="Interne Notizen" name="internal_notes">
                                    <TextArea rows={5}/>
                                </Form.Item>

                                <Form.Item label="Ablehnungsgrund" name="rejection_reason">
                                    <TextArea rows={4}/>
                                </Form.Item>

                                <Button
                                    type="primary"
                                    {...saveButtonProps}
                                    onClick={() => form?.submit()}
                                >
                                    Änderungen speichern
                                </Button>
                            </Form>
                        </Card>
                    </Space>
                )}
            </Show>

            <Modal
                title="Auftrag ablehnen"
                open={rejectOpen}
                onCancel={() => setRejectOpen(false)}
                onOk={doReject}
                confirmLoading={customLoading}
            >
                <Typography.Paragraph>
                    Optionaler Ablehnungsgrund:
                </Typography.Paragraph>
                <TextArea
                    rows={4}
                    value={rejectionReason}
                    onChange={(e) => setRejectionReason(e.target.value)}
                    placeholder="Optionaler Ablehnungsgrund"
                />
            </Modal>
        </>
    );
};
