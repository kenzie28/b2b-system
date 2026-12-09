import { useState } from 'react'
import { Alert, App as AntApp, Button, Card, Form, Input, Spin, Typography } from 'antd'
import { Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext.tsx'

interface ChangePasswordForm {
  new_password: string
}

export default function ChangePasswordPage() {
  const { changePassword, isAuthenticated, mustChangePassword, loading } = useAuth()
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)

  if (loading) {
    return (
      <div className="auth-screen">
        <Spin size="large" />
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }

  const onFinish = async (values: ChangePasswordForm) => {
    setSubmitting(true)
    setFormError(null)
    try {
      await changePassword(values.new_password)
      message.success('Password updated.')
      navigate('/', { replace: true })
    } catch (error: unknown) {
      setFormError(error instanceof Error ? error.message : 'Could not update the password.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-screen">
      <Card className="auth-card">
        <Typography.Title level={3} style={{ textAlign: 'center', marginTop: 0 }}>
          Change password
        </Typography.Title>
        {mustChangePassword ? (
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 16 }}
            title="Please replace your default password before continuing."
          />
        ) : null}
        {formError ? (
          <Alert type="error" showIcon title={formError} style={{ marginBottom: 16 }} />
        ) : null}
        <Typography.Paragraph type="secondary">
          This changes your HRD password, which is also used for the HRD portal.
        </Typography.Paragraph>
        <Form<ChangePasswordForm> layout="vertical" onFinish={onFinish} requiredMark={false}>
          <Form.Item
            name="new_password"
            label="New password"
            rules={[{ required: true, message: 'Enter a new password.' }]}
          >
            <Input.Password autoComplete="new-password" autoFocus />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={submitting}>
            Save
          </Button>
        </Form>
        {!mustChangePassword ? (
          <Button type="link" block onClick={() => navigate('/')} style={{ marginTop: 8 }}>
            Cancel
          </Button>
        ) : null}
      </Card>
    </div>
  )
}
