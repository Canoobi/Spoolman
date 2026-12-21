import {useTranslate} from "@refinedev/core";
import {Button, Result} from "antd";
import React from "react";
import {useLocation} from "react-router";

interface BoundaryProps {
    /** A change of this value (i.e. navigating to another page) clears the error. */
    resetKey: string;
    fallback: React.ReactNode;
    children: React.ReactNode;
}

class Boundary extends React.Component<BoundaryProps, { failed: boolean }> {
    state = {failed: false};

    static getDerivedStateFromError() {
        return {failed: true};
    }

    componentDidUpdate(previous: BoundaryProps) {
        if (this.state.failed && previous.resetKey !== this.props.resetKey) {
            this.setState({failed: false});
        }
    }

    render() {
        return this.state.failed ? this.props.fallback : this.props.children;
    }
}

/**
 * Keeps the menu usable when a single page cannot be shown.
 *
 * Every page is its own file with a name that changes on each release. A tab that was opened before an update asks for
 * a file that no longer exists. Without this boundary the whole interface would go blank.
 */
export const PageErrorBoundary: React.FC<{ children: React.ReactNode }> = ({children}) => {
    const t = useTranslate();
    const {pathname} = useLocation();

    return (
        <Boundary
            resetKey={pathname}
            fallback={
                <Result
                    status="warning"
                    title={t("page_error.title")}
                    subTitle={t("page_error.description")}
                    extra={
                        <Button type="primary" onClick={() => window.location.reload()}>
                            {t("page_error.reload")}
                        </Button>
                    }
                />
            }
        >
            {children}
        </Boundary>
    );
};
