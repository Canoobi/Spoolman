import {useState} from "react";
import axios from "axios";
import {attachFile} from "../api/printRequest";
import type {PublicPrintRequestResponse} from "../types/api";
import {getFileProblem} from "./files";

export type FileUpload = {
    uploading: { name: string; percent: number } | null;
    errors: string[];
    setErrors: (errors: string[]) => void;
    upload: (publicId: string, files: File[]) => Promise<void>;
};

export function getFileErrorMessage(err: unknown): string {
    if (axios.isAxiosError(err)) {
        if (err.response?.status === 401) return "Sitzung ungültig. Bitte erneut anmelden.";
        if (err.response?.status === 409) return "Dieser Auftrag ist nicht mehr öffentlich bearbeitbar.";
        if (typeof err.response?.data?.detail === "string") return err.response.data.detail;
    }
    return "Bitte versuche es erneut.";
}

/** Uploads files one after another. A file that fails is reported and does not stop the others. */
export function useFileUpload(onChange: (request: PublicPrintRequestResponse) => void): FileUpload {
    const [uploading, setUploading] = useState<FileUpload["uploading"]>(null);
    const [errors, setErrors] = useState<string[]>([]);

    const upload = async (publicId: string, files: File[]) => {
        setErrors([]);
        const failed: string[] = [];

        for (const file of files) {
            const problem = getFileProblem(file);
            if (problem) {
                failed.push(`${file.name}: ${problem}`);
                continue;
            }
            setUploading({name: file.name, percent: 0});
            try {
                onChange(await attachFile(publicId, file, (percent) => {
                    setUploading({name: file.name, percent});
                }));
            } catch (err) {
                failed.push(`${file.name}: ${getFileErrorMessage(err)}`);
            }
        }

        setUploading(null);
        setErrors(failed);
    };

    return {uploading, errors, setErrors, upload};
}
