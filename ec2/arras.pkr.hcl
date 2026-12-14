# Amazon EC2 machine image (AMI) of the Arras Energy page server (decision 16.32, #150)
#
#   packer init ec2
#   packer build -var image=ghcr.io/arras-energy/arras:latest ec2
#
# The image runs the Docker image of the page server (Dockerfile, 16.31) as the
# systemd service arras.service. .github/workflows/ec2.yaml builds it from main.

packer {
  required_plugins {
    amazon = {
      version = ">= 1.3.0"
      source  = "github.com/hashicorp/amazon"
    }
  }
}

variable "region" {
  type        = string
  default     = "us-west-2"
  description = "AWS region of the AMI"
}

variable "instance_type" {
  type        = string
  default     = "t3.small"
  description = "instance type of the build instance"
}

variable "image" {
  type        = string
  default     = "ghcr.io/arras-energy/arras:latest"
  description = "Docker image of the page server, pinned by digest in the AMI"
}

variable "commit" {
  type        = string
  default     = "unknown"
  description = "arras commit of the image, recorded in the AMI tags"
}

variable "ami_users" {
  type        = list(string)
  default     = []
  description = "AWS account IDs that may launch the AMI"
}

locals {
  built = formatdate("YYYYMMDD-hhmmss", timestamp())
}

source "amazon-ebs" "arras" {
  region          = var.region
  instance_type   = var.instance_type
  ami_name        = "arras-${local.built}-${substr(var.commit, 0, 7)}"
  ami_description = "Arras Energy page server (${var.image}, commit ${var.commit})"
  ami_users       = var.ami_users
  imds_support    = "v2.0"
  ssh_username    = "ubuntu"

  source_ami_filter {
    filters = {
      name                = "ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"
      root-device-type    = "ebs"
      virtualization-type = "hvm"
    }
    owners      = ["099720109477"] # Canonical
    most_recent = true
  }

  launch_block_device_mappings {
    device_name           = "/dev/sda1"
    volume_size           = 16
    volume_type           = "gp3"
    delete_on_termination = true
  }

  tags = {
    Name        = "arras"
    Application = "arras"
    Commit      = var.commit
    Image       = var.image
    Built       = local.built
  }
  snapshot_tags = {
    Application = "arras"
    Commit      = var.commit
  }
  run_tags = {
    Name = "packer-arras"
  }
}

build {
  sources = ["source.amazon-ebs.arras"]

  provisioner "file" {
    sources     = ["${path.root}/arras.service", "${path.root}/arras-start.sh"]
    destination = "/tmp/"
  }

  provisioner "shell" {
    script           = "${path.root}/setup.sh"
    environment_vars = ["ARRAS_IMAGE=${var.image}"]
    execute_command  = "chmod +x {{ .Path }}; {{ .Vars }} sudo -E {{ .Path }}"
  }

  post-processor "manifest" {
    output     = "manifest.json"
    strip_path = true
  }
}
