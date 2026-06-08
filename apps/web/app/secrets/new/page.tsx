import { PageHeader } from "../../../components/layout/PageHeader";
import { SecretCreateForm } from "../../../components/secret-create-form";
import { Card } from "../../../components/ui/Card";

export default function NewSecretPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Create Secret"
        description="Store a new secret value for future template deploys. The value is accepted once and never revealed after creation."
      />
      <Card title="Secret Metadata" description="Secret scope is fixed to global in Stage 14E. External vaults and rotation are out of scope.">
        <SecretCreateForm />
      </Card>
    </div>
  );
}
