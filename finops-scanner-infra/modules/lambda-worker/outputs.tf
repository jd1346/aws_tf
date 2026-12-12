output "function_arn" {
  value = aws_lambda_function.this.arn
}

output "function_name" {
  value = aws_lambda_function.this.function_name
}

output "exec_role_arn" {
  value = aws_iam_role.exec.arn
}

output "exec_role_name" {
  value = aws_iam_role.exec.name
}