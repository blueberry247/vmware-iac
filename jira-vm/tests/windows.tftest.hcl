# Read-only vCenter inventory check. No clone or domain join.
run "windows_shared_storage" {
  command = plan
  variables {
    vm_os       = "Windows Server 2022"
    vm_name     = "WIN-PLAN-CHECK"
    vm_hostname = "win-plan-check"
    vm_network  = "NESTED-MGMT"
    vm_cpu      = 2
    vm_memory   = 4096
  }
  assert {
    condition = (
      length(data.vsphere_host.local) == 0 &&
      data.vsphere_datastore.datastore.name == "NFS-Shared-DS02" &&
      local.selected_template.guest_id == "windows2019srvNext_64Guest" &&
      local.selected_template.scsi_type == "lsilogic-sas" &&
      local.selected_template.disks[0].size == 60 &&
      local.selected_template.disks[0].thin_provisioned &&
      local.selected_template.network_interface_types[0] == "vmxnet3"
    )
    error_message = "Check the Windows template guest type, SCSI controller, thin disk and NIC."
  }
}
