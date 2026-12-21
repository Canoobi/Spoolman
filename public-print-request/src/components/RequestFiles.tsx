import {useState} from "react";
import {Alert, Button, Popconfirm, Progress, Space, Typography, Upload} from "antd";
import {removeFile} from "../api/printRequest";
import type {PublicPrintRequestResponse} from "../types/api";
import {ACCEPTED_FILES, FILE_HINT} from "../utils/files";
import {formatFileSize} from "../utils/format";
import {type FileUpload, getFileErrorMessage} from "../utils/useFileUpload";

type Props = {
    request: PublicPrintRequestResponse;
    editable: boolean;
    fileUpload: FileUpload;
    onChange: (request: PublicPrintRequestResponse) => void;
};

export function RequestFiles({request, editable, fileUpload, onChange}: Props) {
    const {uploading, errors, setErrors, upload} = fileUpload;
    const [removingId, setRemovingId] = useState<number | null>(null);

    const handleRemove = async (fileId: number) => {
        setErrors([]);
        setRemovingId(fileId);
        try {
            onChange(await removeFile(request.public_id, fileId));
        } catch (err) {
            setErrors([`Datei konnte nicht entfernt werden. ${getFileErrorMessage(err)}`]);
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
                            if (file === files[files.length - 1]) void upload(request.public_id, files);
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
                        {FILE_HINT}
                    </Typography.Text>
                </>
            )}
        </Space>
    );
}
