export type Employee = { id: number; name: string; nfc_id: string; role: string; sector: string; active: boolean; created_at: string }
export type Rule = { id: number; name: string; role: string | null; sector: string | null; required_ppe: string[]; created_at: string; updated_at: string }
export type Device = { preview_supported?: boolean; id: number; device_id: string; name: string; last_seen: string | null; status: string; created_at: string }
export type Detection = { label: string; confidence: number; bbox: [number, number, number, number] }
export type Inspection = { id: number; employee: Employee; device: Device; timestamp: string; status: string; required_ppe: string[]; detected_ppe: string[]; missing_ppe: string[]; processing_time_ms: number | null; error: string | null; detections: Detection[]; annotated_image_url: string | null }
export type Summary = { total_inspections: number; compliant: number; non_compliant: number; compliance_rate: number; devices_online: number; devices_offline: number }

export type DebugImage = {
  id: string; inspection_id: number; device_id: string; employee: string;
  received_at: string; width: number; height: number; size_bytes: number;
  content_type: string; status: string; processing_time_ms: number | null;
}
export type DebugImageDetails = DebugImage & {
  detections: Detection[]; required_ppe: string[]; detected_ppe: string[];
  missing_ppe: string[]; error: string | null; original_url: string;
  annotated_url: string | null;
}
export type DevMqttStatus = {
  connected: boolean; host: string; port: number; last_connection: string | null;
  last_message: string | null; message_count: number;
}
export type DevMqttMessage = { id: number; timestamp: string; topic: string; payload: string }
export type DevOverviewData = {
  backend_online: boolean; database_ok: boolean; mqtt: DevMqttStatus;
  vision_provider: string; devices_online: number; last_device: Device | null;
  last_inspection: { id: number; status: string; timestamp: string } | null;
  last_image: string | null; image_count: number; mqtt_message_count: number;
}
export type VisionAnalysis = {
  detections: Detection[]; processing_time_ms: number;
  annotated_image_base64: string | null;
}
