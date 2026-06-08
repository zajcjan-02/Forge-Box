import Link from "next/link";

import { PageHeader } from "../../../components/layout/PageHeader";
import { SecretDetailPanel } from "../../../components/secret-detail-panel";
import { ErrorState } from "../../../components/ui/ErrorState";
import { getSecret } from "../../../lib/api";

type SecretDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};

export default async function SecretDetailPage({ params }: SecretDetailPageProps) {
  const { id } = await params;
  const secret = await getSecret(id);

  if (!secret) {
    return (
      <div className="space-y-4">
        <ErrorState title="Secret not found." message="The requested secret could not be loaded." />
        <Link href="/secrets" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to secrets
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={secret.name}
        description="Stored secret metadata, deletion controls, and write-only handling details."
        actions={
          <Link href="/secrets" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Back to secrets
          </Link>
        }
      />
      <SecretDetailPanel initialSecret={secret} />
    </div>
  );
}
