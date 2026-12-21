import {useState} from "react";
import {Alert, Button, Popconfirm, Progress, Space, Typography, Upload} from "antd";
import axios from "axios";
import {attachFile, removeFile} from "../api/printRequest";
import type {PublicPrintRequestResponse} from "../types/api";
import {formatFileSize} from "../utils/format";

const MAX_FILE_SIZE = 50 * 1024 * 1024;
const ACCEPTED_FILES = ".stl,.3mf,.step,.stp,.obj,.zip,.pdf,.png,.jpg,.jpeg";

type Props = {
    request: PublicPrintRequestResponse;
    editable: boolean;
    onChange: (request: PublicPrintRequestResponse) => void;
};

function getErrorMessage(err: unknown): string {
    if (axios.isAxiosError(err)) {
        if (err.response?.status === 401) return "Sitzung ungültig. Bitte erneut anmelden.";
        if (err.response?.status === 409) return "Dieser Auftrag ist nicht mehr öffentlich bearbeitbar.";
        if (typeof err.response?.data?.detail === "string") return err.response.data.detail;
    }
    return "Bitte versuche es erneut.";
}

export function RequestFiles({request, editable, onChange}: Props) {
    const [uploading, setUploading] = useState<{ name: string; percent: number } | null>(null);
    const [removingId, setRemovingId] = useState<number | null>(null);
    const [errors, setErrors] = useState<string[]>([]);

    const handleUpload = async (files: File[]) => {
        setErrors([]);
        const failed: string[] = [];

        for (const file of files) {
            if (file.size > MAX_FILE_SIZE) {
                failed.push(`${file.name}: Eine Datei darf höchstens 50 MB groß sein.`);
                continue;
            }
            setUploading({name: file.name, percent: 0});
            try {
                onChange(await attachFile(request.public_id, file, (percent) => {
                    setUploading({name: file.name, percent});
                }));
            } catch (err) {
                failed.push(`${file.name}: ${getErrorMessage(err)}`);
            }
        }

        setUploading(null);
        setErrors(failed);
    };

    const handleRemove = async (fileId: number) => {
        setErrors([]);
        setRemovingId(fileId);
        try {
            onChange(await removeFile(request.public_id, fileId));
        } catch (err) {
            setErrors([`Datei konnte nicht entfernt werden. ${getErrorMessage(err)}`]);
        } finally {
            setRemovingId(null);
        }
    };

    return (
        <Space direction="vertical" size={12} style={{width: "100%"}}>
            {request.files.map((file) => (
                <div key={file.id} style={{display: "flex", alignItems: "center", gap: 12}}>
                    <span style={{flex: 1, minWidth: 0, overflowWrap: "anywhere"}}>
                        {file.name}{" "}
                        <Typography.Text type="secondary">({formatFileSize(file.size)})</Typography.Text>
                    </span>
                    {editable && (
                        <Popconfirm
                            title={`„${file.name}“ entfernen?`}
                            okText="Entfernen"
                            cancelText="Abbrechen"
                            onConfirm={() => handleRemove(file.id)}
                        >
                            <Button size="small" danger loading={removingId === file.id}>
                                Entfernen
                            </Button>
                        </Popconfirm>
                    )}
                </div>
            ))}

            {request.files.length === 0 && !editable && (
                <Typography.Text type="secondary">Keine Dateien angehängt.</Typography.Text>
            )}

            {errors.length > 0 && (
                <Alert
                    type="error"
                    showIcon
                    message={errors.map((error) => <div key={error}>{error}</div>)}
                />
            )}

            {editable && (
                <>
                    <Upload
                        multiple
                        accept={ACCEPTED_FILES}
                        showUploadList={false}
                        disabled={uploading !== null}
                        beforeUpload={(file, files) => {
                            // Called once per file; the whole selection is sent with the last one.
                            if (file === files[files.length - 1]) void handleUpload(files);
                            return false;
                        }}
                    >
                        <Button loading={uploading !== null}>Dateien anhängen</Button>
                    </Upload>
                    {uploading && (
                        <div>
                            <Typography.Text>{uploading.name}</Typography.Text>
                            <Progress percent={uploading.percent}/>
                        </div>
                    )}
                    <Typography.Text type="secondary">
                        STL, 3MF, STEP, OBJ, ZIP, PDF, PNG oder JPG. Bis zu 10 Dateien mit je höchstens 50 MB.
                    </Typography.Text>
                </>
            )}
        </Space>
    );
}
