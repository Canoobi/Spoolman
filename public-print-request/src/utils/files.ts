export const MAX_FILES = 10;
export const ACCEPTED_FILES = ".stl,.3mf,.step,.stp";
export const FILE_HINT = "STL, 3MF oder STEP. Bis zu 10 Dateien mit je höchstens 50 MB.";

const MAX_FILE_SIZE = 50 * 1024 * 1024;

/** Returns why a file cannot be attached, or null. The server checks the same, see spoolman/print_request_files.py. */
export function getFileProblem(file: File): string | null {
    const suffix = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    if (!ACCEPTED_FILES.split(",").includes(suffix)) return "Erlaubt sind STL, 3MF und STEP.";
    if (file.size > MAX_FILE_SIZE) return "Eine Datei darf höchstens 50 MB groß sein.";
    if (file.size === 0) return "Die Datei ist leer.";
    return null;
}
