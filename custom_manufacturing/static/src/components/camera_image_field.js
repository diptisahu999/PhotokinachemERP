/** @odoo-module **/

import { Component, useState, useRef, onMounted, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Dialog } from "@web/core/dialog/dialog";
import { ImageField, imageField } from "@web/views/fields/image/image_field";


export class CameraCaptureDialog extends Component {
    static template = "custom_manufacturing.CameraCaptureDialog";
    static components = { Dialog };
    static props = ["title", "onCapture", "close"];

    setup() {
        this.videoRef = useRef("video");
        this.canvasRef = useRef("canvas");
        this.state = useState({
            facingMode: "environment",
            devices: [],
            selectedDeviceId: "",
            capturedDataUrl: "",
            error: "",
            loading: false,
            cameraActive: false,
        });
        this._stream = null;

        onMounted(() => {
            this.startCamera("environment");
        });

        onWillUnmount(() => {
            this.stopStream();
        });
    }

    stopStream() {
        if (this._stream) {
            for (const track of this._stream.getTracks()) {
                track.stop();
            }
            this._stream = null;
        }
        if (this.videoRef.el) {
            this.videoRef.el.srcObject = null;
        }
        this.state.cameraActive = false;
    }

    async refreshDevices() {
        if (!navigator.mediaDevices?.enumerateDevices) {
            return;
        }
        try {
            const allDevices = await navigator.mediaDevices.enumerateDevices();
            const videoInputs = allDevices
                .filter((d) => d.kind === "videoinput")
                .map((d, idx) => ({
                    deviceId: d.deviceId,
                    label: d.label || `Camera ${idx + 1}`,
                }));
            this.state.devices = videoInputs;
        } catch {
            // Device enumeration may be restricted until permission is granted.
        }
    }

    async startCamera(facingMode = this.state.facingMode, deviceId = "") {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            this.state.error =
                "Live camera preview requires HTTPS or localhost. Use the Front / Back camera file buttons below.";
            return;
        }

        this.stopStream();
        this.state.loading = true;
        this.state.error = "";
        this.state.facingMode = facingMode;

        const videoConstraints = deviceId
            ? { deviceId: { exact: deviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
            : { facingMode: { ideal: facingMode }, width: { ideal: 1280 }, height: { ideal: 720 } };

        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: videoConstraints,
                audio: false,
            });
            this._stream = stream;
            const videoEl = this.videoRef.el;
            if (videoEl) {
                videoEl.srcObject = stream;
                await videoEl.play();
            }
            const [track] = stream.getVideoTracks();
            const settings = track?.getSettings?.() || {};
            this.state.selectedDeviceId = settings.deviceId || deviceId || "";
            await this.refreshDevices();
            this.state.cameraActive = true;
        } catch (err) {
            this.state.error = `Unable to access camera (${err.name || "Permission/Device error"}). You can switch camera or use the file capture buttons below.`;
        } finally {
            this.state.loading = false;
        }
    }

    switchCamera(mode) {
        this.state.capturedDataUrl = "";
        this.startCamera(mode, "");
    }

    onDeviceChange(ev) {
        const deviceId = ev.target.value;
        this.state.capturedDataUrl = "";
        this.startCamera(this.state.facingMode, deviceId);
    }

    captureFrame() {
        const videoEl = this.videoRef.el;
        const canvasEl = this.canvasRef.el;
        if (!videoEl || !canvasEl || !videoEl.videoWidth || !videoEl.videoHeight) {
            return;
        }
        canvasEl.width = videoEl.videoWidth;
        canvasEl.height = videoEl.videoHeight;
        const ctx = canvasEl.getContext("2d");
        ctx.drawImage(videoEl, 0, 0, canvasEl.width, canvasEl.height);
        this.state.capturedDataUrl = canvasEl.toDataURL("image/jpeg", 0.9);
    }

    retake() {
        this.state.capturedDataUrl = "";
        if (!this._stream) {
            this.startCamera(this.state.facingMode, this.state.selectedDeviceId);
        }
    }

    async confirmPhoto() {
        if (!this.state.capturedDataUrl) {
            return;
        }
        const base64 = this.state.capturedDataUrl.split(",")[1];
        this.stopStream();
        await this.props.onCapture(base64);
        this.props.close();
    }

    onFallbackFileChange(ev) {
        const file = ev.target.files?.[0];
        if (!file) {
            return;
        }
        const reader = new FileReader();
        reader.onload = () => {
            if (typeof reader.result === "string") {
                this.state.capturedDataUrl = reader.result;
                this.state.error = "";
            }
        };
        reader.readAsDataURL(file);
    }
}


export class CameraImageField extends Component {
    static template = "custom_manufacturing.CameraImageField";
    static components = { ImageField };
    static props = ["*"];

    setup() {
        this.dialog = useService("dialog");
    }

    openCameraModal() {
        const label =
            this.props.name === "photo_before"
                ? "Before Photo"
                : this.props.name === "photo_after"
                ? "After Photo"
                : "Photo";
        this.dialog.add(CameraCaptureDialog, {
            title: `Capture ${label}`,
            onCapture: async (base64) => {
                await this.props.record.update({ [this.props.name]: base64 });
            },
        });
    }
}

export const cameraImageField = {
    ...imageField,
    component: CameraImageField,
};

registry.category("fields").add("camera_image", cameraImageField);
