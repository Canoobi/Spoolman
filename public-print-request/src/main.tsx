import React from "react";
import ReactDOM from "react-dom/client";
import {ConfigProvider} from "antd";
import {RouterProvider} from "react-router-dom";
import deDE from "antd/es/locale/de_DE";
import dayjs from "dayjs";
import "dayjs/locale/de";
import {router} from "./router";
import "./styles.css";

dayjs.locale("de");

ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
        <ConfigProvider
            locale={deDE}
            theme={{
                token: {
                    colorPrimary: "#1677ff",
                    borderRadius: 10,
                },
            }}
        >
            <RouterProvider router={router}/>
        </ConfigProvider>
    </React.StrictMode>
);
