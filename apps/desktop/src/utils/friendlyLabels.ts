import { OrbitoApiError } from "../api/client";
import type { AgentApprovalStatus, AgentRiskLevel } from "../api/types";

const TOOL_LABELS: Record<string, string> = {
  create_goal: "Tạo mục tiêu",
  create_project: "Tạo dự án",
  create_milestone: "Tạo cột mốc",
  create_task: "Tạo công việc",
  update_task: "Cập nhật công việc",
  archive_task: "Lưu trữ công việc",
  add_task_dependency: "Thêm ràng buộc thứ tự",
  remove_task_dependency: "Gỡ ràng buộc thứ tự",
  propose_memory: "Đề xuất ghi nhớ",
  retrieve_context: "Đọc ngữ cảnh công việc",
};

const RISK_LABELS: Record<AgentRiskLevel, string> = {
  tier0: "Chỉ đọc",
  tier1: "Thay đổi nhẹ",
  tier2: "Thay đổi quan trọng",
};

const APPROVAL_STATUS_LABELS: Record<AgentApprovalStatus, string> = {
  proposed: "Đề xuất",
  awaiting_approval: "Chờ duyệt",
  approved: "Đã duyệt",
  rejected: "Đã từ chối",
  executed: "Đã thực hiện",
  failed: "Chưa thực hiện được",
};

const ACTION_TYPE_LABELS: Record<string, string> = {
  create: "Tạo mới",
  update: "Cập nhật",
  archive: "Lưu trữ",
  unarchive: "Khôi phục",
  delete: "Xóa vĩnh viễn",
  add_dep: "Thêm ràng buộc",
  remove_dep: "Gỡ ràng buộc",
  undo: "Hoàn tác",
};

const ENTITY_TYPE_LABELS: Record<string, string> = {
  goal: "Mục tiêu",
  project: "Dự án",
  milestone: "Cột mốc",
  task: "Công việc",
  task_dependency: "Ràng buộc công việc",
  memory: "Ghi nhớ",
};

const PRIORITY_LABELS: Record<string, string> = {
  low: "Thấp",
  medium: "Trung bình",
  high: "Cao",
  urgent: "Khẩn cấp",
};

const STATUS_LABELS: Record<string, string> = {
  todo: "Chưa làm",
  in_progress: "Đang làm",
  blocked: "Đang bị chặn",
  done: "Hoàn thành",
  cancelled: "Đã hủy",
  planned: "Lên kế hoạch",
  active: "Đang thực hiện",
  paused: "Tạm dừng",
  completed: "Hoàn thành",
};

const MEMORY_TYPE_LABELS: Record<string, string> = {
  preference: "Thói quen / Ưu tiên",
  constraint: "Nguyên tắc / Ràng buộc",
  fact: "Thông tin cá nhân",
  project_note: "Ghi chú dự án",
};

export function getFriendlyToolLabel(toolName: string): string {
  return TOOL_LABELS[toolName] ?? toolName;
}

export function getFriendlyRiskLabel(risk: AgentRiskLevel): string {
  return RISK_LABELS[risk] ?? risk;
}

export function getFriendlyApprovalStatusLabel(status: AgentApprovalStatus): string {
  return APPROVAL_STATUS_LABELS[status] ?? status;
}

export function getFriendlyActionTypeLabel(actionType: string): string {
  return ACTION_TYPE_LABELS[actionType] ?? actionType;
}

export function getFriendlyEntityTypeLabel(entityType: string): string {
  return ENTITY_TYPE_LABELS[entityType] ?? entityType;
}

export function getFriendlyLiveStatus(
  eventName: string,
  data: Record<string, unknown>,
): string {
  if (eventName === "tool_started") {
    const toolName = String(data.tool_name ?? "");
    if (toolName === "retrieve_context") {
      return "Đang đọc ngữ cảnh công việc và ghi nhớ...";
    }
    return `Đang thực hiện: ${getFriendlyToolLabel(toolName)}...`;
  }
  if (eventName === "status_changed") {
    const stage = String(data.stage ?? "");
    const status = String(data.status ?? "");
    if (stage === "rate_limit_backoff" || status === "retrying") {
      const attempt = data.attempt ? ` (lần ${String(data.attempt)})` : "";
      return `Google Gemini đang tạm giới hạn lượt gọi, tự động thử lại${attempt}...`;
    }
    if (stage === "plan_and_propose") {
      return "Trợ lý AI đang phân tích và soạn kế hoạch...";
    }
    if (status === "resuming") {
      return "Đang áp dụng các đề xuất bạn đã chọn...";
    }
    return "Trợ lý AI đang xử lý...";
  }
  if (eventName === "approval_required") {
    return "Đã có đề xuất — vui lòng xem và xác nhận bên dưới.";
  }
  return "Đang xử lý...";
}

export function getFriendlyErrorMessage(
  err: unknown,
  fallback = "Thao tác chưa thể hoàn tất. Vui lòng thử lại.",
): string {
  if (err instanceof OrbitoApiError) {
    switch (err.code) {
      case "llm_rate_limited":
        return "Google Gemini đang tạm giới hạn lượt gọi. Vui lòng đợi 10–30 giây rồi thử lại.";
      case "llm_auth_error":
        return "Khóa Gemini API chưa hợp lệ. Hãy kiểm tra lại khóa trong mục Cài đặt.";
      case "llm_not_configured":
        return "Bạn chưa thêm khóa Gemini API. Hãy mở mục Cài đặt để cấu hình.";
      case "llm_timeout":
        return "Google Gemini phản hồi quá lâu. Vui lòng thử gửi lại.";
      case "llm_network_error":
        return "Không thể kết nối tới Google Gemini. Hãy kiểm tra mạng Internet.";
      case "undo_version_conflict":
        return "Mục này đã được chỉnh sửa sau thao tác đó nên không thể tự động hoàn tác để tránh ghi đè dữ liệu mới.";
      case "already_undone":
        return "Thao tác này đã được hoàn tác trước đó.";
      case "undo_not_supported":
        return "Thao tác này không hỗ trợ hoàn tác (ví dụ: xóa vĩnh viễn).";
      case "has_children":
        return "Không thể xóa mục này vì vẫn còn mục con bên trong. Hãy xóa hoặc di chuyển mục con trước.";
      case "dependency_exists":
        return "Ràng buộc giữa hai công việc này đã tồn tại.";
      default:
        return err.message || fallback;
    }
  }
  if (err instanceof Error && err.message.trim()) {
    return err.message;
  }
  return fallback;
}

/**
 * Produce concise human-readable Vietnamese detail bullets from a proposal's JSON payload.
 */
export function formatProposalDetails(payloadJson: string): string[] {
  try {
    const parsed: unknown = JSON.parse(payloadJson);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return [];
    }
    const obj = parsed as Record<string, unknown>;
    const target =
      obj.update && typeof obj.update === "object" && !Array.isArray(obj.update)
        ? (obj.update as Record<string, unknown>)
        : obj;

    const lines: string[] = [];
    if (typeof target.title === "string" && target.title.trim()) {
      lines.push(`Tên: ${target.title}`);
    }
    if (typeof target.content === "string" && target.content.trim()) {
      lines.push(`Nội dung: ${target.content}`);
    }
    if (typeof target.memory_type === "string") {
      lines.push(`Phân loại: ${MEMORY_TYPE_LABELS[target.memory_type] ?? target.memory_type}`);
    }
    if (typeof target.status === "string") {
      lines.push(`Trạng thái: ${STATUS_LABELS[target.status] ?? target.status}`);
    }
    if (typeof target.priority === "string") {
      lines.push(`Ưu tiên: ${PRIORITY_LABELS[target.priority] ?? target.priority}`);
    }
    if (typeof target.scheduled_date === "string" && target.scheduled_date) {
      lines.push(`Ngày thực hiện: ${target.scheduled_date}`);
    }
    if (typeof target.due_date === "string" && target.due_date) {
      lines.push(`Hạn chót: ${target.due_date}`);
    }
    if (typeof target.target_date === "string" && target.target_date) {
      lines.push(`Mục tiêu ngày: ${target.target_date}`);
    }
    if (typeof target.description === "string" && target.description.trim()) {
      lines.push(`Mô tả: ${target.description}`);
    }
    return lines;
  } catch {
    return [];
  }
}

export function formatShortTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
