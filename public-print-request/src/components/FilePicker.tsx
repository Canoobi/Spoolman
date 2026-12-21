import {useState} from "react";
import {Alert, Button, Space, Typography, Upload} from "antd";
import {ACCEPTED_FILES, FILE_HINT, getFileProblem, MAX_FILES} from "../utils/files";
import {formatFileSize} from "../utils/format";

type Props = {
    files: File[];
    disabled?: boolean;
    onChange: (files: File[]) => void;
};

/** Collects files for a request that does not exist yet. They are uploaded once it has been created. */
export function FilePicker({files, disabled, onChange}: Props) {
    const [errors, setErrors] = useState<string[]>([]);

    const handleSelect = (selected: File[]) => {
        const accepted = [...files];
        const refused: string[] = [];

        for (const file of selected) {
            const problem = getFileProblem(file)
                ?? (accepted.length >= MAX_FILES ? `Mehr als ${MAX_FILES} Dateien pro Auftrag gehen nicht.` : null);
            if (problem) refused.push(`${file.name}: ${problem}`);
            else accepted.push(file);
        }

        setErrors(refused);
        onChange(accepted);
    };

    const handleRemove = (index: number) => {
        setErrors([]);
        onChange(files.filter((_, position) => position !== index));
    };

    return (
        <Space direction="vertical" size={12} style={{width: "100%"}}>
            {files.map((file, index) => (
                <div key={index} style={{display: "flex", alignItems: "center", gap: 12}}>
                    <span style={{flex: 1, minWidth: 0, overflowWrap: "anywhere"}}>
                        {file.name}{" "}
                        <Typography.Text type="secondary">({formatFileSize(file.size)})</Typography.Text>
                    </span>
                    <Button size="small" danger disabled={disabled} onClick={() => handleRemove(index)}>
                        Entfernen
                    </Button>
                </div>
            ))}

            {errors.length > 0 && (
                <Alert
                    type="error"
                    showIcon
                    message={errors.map((error, index) => <div key={index}>{error}</div>)}
                />
            )}

            <Upload
                multiple
                accept={ACCEPTED_FILES}
                showUploadList={false}
                disabled={disabled}
                beforeUpload={(file, selected) => {
                    // Called once per file; the whole selection is taken over with the last one.
                    if (file === selected[selected.length - 1]) handleSelect(selected);
                    return false;
                }}
            >
                <Button disabled={disabled}>Dateien auswählen</Button>
            </Upload>
            <Typography.Text type="secondary">{FILE_HINT}</Typography.Text>
        </Space>
    );
}
