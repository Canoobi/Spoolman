import {Fragment, type ReactNode} from "react";

type Entry = {
    label: string;
    value: ReactNode;
};

type Props = {
    entries: Entry[];
};

export function ReadonlyFieldGrid({entries}: Props) {
    return (
        <div className="readonly-grid">
            {entries.map((entry) => (
                <Fragment key={entry.label}>
                    <div className="readonly-grid__label">
                        {entry.label}
                    </div>
                    <div className="readonly-grid__value">
                        {entry.value}
                    </div>
                </Fragment>
            ))}
        </div>
    );
}
