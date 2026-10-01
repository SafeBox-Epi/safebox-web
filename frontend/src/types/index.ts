export type Employee = { id: number; name: string; nfc_id: string; role: string; sector: string; active: boolean; created_at: string }
export type Rule = { id: number; name: string; role: string | null; sector: string | null; required_ppe: string[]; created_at: string; updated_at: string }
export type Device = { id: number; device_id: string; name: string; last_seen: string | null; status: string; created_at: string }
export type Detection = { label: string; confidence: number; bbox: [number, number, number, number] }
export type Inspection = { id: number; employee: Employee; device: Device; timestamp: string; status: string; required_ppe: string[]; detected_ppe: string[]; missing_ppe: string[]; processing_time_ms: number | null; error: string | null; detections: Detection[]; annotated_image_url: string | null }
export type Summary = { total_inspections: number; compliant: number; non_compliant: number; compliance_rate: number; devices_online: number; devices_offline: number }
