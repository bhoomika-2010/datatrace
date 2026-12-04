import { useNavigate } from "@tanstack/react-router";
import { toast } from "sonner";
import { missingInputsOf } from "@/services/api";

/** Toast for a failed Run. When the run was refused because data is missing, offer to go and provide it. */
export function useRunErrorHandler(projectId: string) {
  const navigate = useNavigate();
  return (error: Error, versionId: number | null | undefined) => {
    const missing = missingInputsOf(error);
    if (missing.length && versionId != null)
      toast.error(error.message, {
        action: {
          label: "Provide data",
          onClick: () =>
            navigate({
              to: "/projects/$projectId/versions/$versionId",
              params: { projectId, versionId: String(versionId) },
            }),
        },
      });
    else toast.error(error.message);
  };
}
